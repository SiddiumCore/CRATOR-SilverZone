---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-27
tags: [crator, decision/adr, accuracy, omr, engine, edition]
---

# ADR-040: Second mark "Decide": the team's marking policy answers every question

- Status: accepted and in source on 27 October 2026 (in-house edition, [[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]); validated on synthetic sheets and the two real repository scans; the owner's real batches are still to be run (he asked to wait while his PC is busy).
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
small dot or a thin slash keeps **only the fill** (a tick still counts, as D17/D18).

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
single-answer field (`SINGLE_LABELS`, as ADR-030). `src/engine/decide.py`:

1. **Settled rows keep the ordinary reading** (identical answers, about 0.3 ms a page extra): a row is
   settled when either no option is marked and every option is *quiet*, or exactly one option is dark, at least 72% ink
   in its centre, and the others are quiet. *Quiet*: box average within 6 grey levels of the column's clean level,
   centre ink within 0.01 of it, centre-square mean within 3 and its third-darkest pixel within 30. The clean level is
   the column's third-cleanest bubble on the page; a column more than 8 levels darker than the block's others (every
   row marked, as Input_2 questions 11-20) uses the block's level.
2. **Every other row is decided from added ink.** Each option's window (1.6 outer ring radii) minus this page's
   median clean window of the same option (dilated a pixel), so the print, letters and scan level cancel. Ring geometry
   from the block's ring finder, tried once more on a softened crop of the block when it misses (it misses on
   olympiad-50 questions 31-40 at some sharpness levels), else box-based.
3. **Each option is classified** (`_classify`): none; *circle* (ink around 60% of the directions just outside the ring,
   nothing inside); *fill* (ink deeper than 0.28 ring radii over 12% of the bubble after closing 5-px gaps, or ink of
   30+ deeper than 0.4 radii: a light fill under a dark cross); *cancel* (the two strongest strokes cross near the
   centre with four inked arms, each at least 1.2 and together 2.6 radii long, slender (total length at least 6.5
   band widths), holding 85% of the ink, and both steeper than 30 degrees from horizontal (an upright X; a flat
   stroke belongs to a plus, hash or star); the meeting point is looked for up to 0.15 radii around where the two
   lines cross, because lines close in direction cross imprecisely); else *stroke*: dot (needs a darkest tenth of at
   least 50: paper specks reach 48, faint pencil dots on harsh scans 51), single line, or drawn (tick, loop,
   scribble, star, hash). Ink pieces that do not reach the bubble (printed letters above a block's first
   row, question numbers) and specks under 6 pixels are left out; a non-fill option's ink that crosses the midline
   towards a filled option is that fill's tail.
4. **The row's answer** (`_choose`): cancelled and empty options never count. With one mark left, it counts. With
   several: fills count when at least 70% as strong (mean added darkness inside the ring) as the strongest fill or
   solid (120+); beside a fill, a drawn stroke or circle counts when its darkest tenth reaches 70 and 45% of the fill's
   darkness, while dots and single lines never do; without a fill, marks count when their darkest tenth reaches 45% of
   the darkest mark's.
5. **No flags.** The answer goes out as the letters chosen (`AB` for two). `assemble.py` raises no *Multiple marks*,
   *Unclear mark*, *Light mark* or *Read from centre* for a decided label (stats index 6); a required field left blank
   still raises *Required but blank*, and a roll number, name or date position with two marks still raises
   *Multiple marks* (`*`), because it holds one character.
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
- Speed: on ordinary pages Decide costs 0.28-0.32 ms a page more (best of 15 alternating runs on 8 pages: strong 7.7,
  Decide 8.0 ms for bubble reading), well under 1% of a sheet; an unsettled row costs about 2 ms. The fast path's 72%
  matters: real pen fills measure 0.76-0.85 centre ink (an 80% limit sent most real rows to the slow path), crosses at
  most 0.53, a heavy tick and cross up to 0.7. To be measured with `tools/bench_speed.py` on the owner's batches.
- Not yet run on the owner's real batches (EBSR002 1,289 sheets, Input about 1,992): pending his go.

## Invariants

- Ordinary rows (one solid fill, or nothing) read exactly as Flag if strong.
- Decide never raises a review flag on a single-answer bubble answer; errors and ID problems still go to people.
- Thresholds hold for every customer design; the second-mark examples (a designer sheet, not olympiad-50) read as the
  policy says under 12 scan variations.

## Validation (27 October 2026)

- Bench (`tests/decide_cases.py`): all 34 cases plus X01/X02 drawn on the olympiad-50 reference scan, pen or pencil
  per row, through the straightened-scan size; 10 pages each (550 rows): normal 548/550, harsh 547/550 (two seeds),
  2.5 px shift 548/550; ordinary fills and blanks all right.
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

## Related code and notes

`src/engine/decide.py`, `src/engine/marks.py` (`read_marks` hook), `src/generic/assemble.py`, `src/generic/fields.py`,
`src/generic/calibrate.py`, `src/engine/settings.py`, `src/tools/make_second_mark_examples.py`,
`web/src/components/SecondMark.tsx`, `ReadingSettings.tsx`, `second-mark/examples.json`, `tests/decide_cases.py`,
`tests/test_decide_policy.py`; Guide sections `drawer-second-mark`, `process-reading`;
[[Knowledge/CRATOR/06_Challenges/Decide Policy Challenges|Decide Policy Challenges]].
