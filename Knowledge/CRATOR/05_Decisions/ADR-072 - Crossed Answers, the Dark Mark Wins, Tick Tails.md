---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-12-23
tags: [crator, decision/adr, accuracy, omr, decide, marking-rules, silverzone-only]
---

# ADR-072: A crossed-out answer gives way to a clean one, the dark mark wins, a tick's tail is no answer

- Status: accepted by the owner and built in source on 22 and 23 December 2026 (rules: branch `wp-m` from `launch` 7a5429b =
  2.6.3: first version `8903a8d`, second `6850a88`, third and final `ef6d63d`; pictures, texts, Guide and these notes: branch
  `wp-m-docs`). SilverZone 2.7.0: build `2.7.0-495592e-20261222T222200Z` of 23 December 2026; its pre-signing check had no
  failed row (40 passed, 9 not run). Published on 23 December 2026, 04:48 IST.
  "Correction: blocks of few rows" below is in SilverZone 2.8.0.
- Scope: Second mark **Decide** only, so SilverZone only. The main CRATOR has no Decide policy: nothing for
  `Update_this.md`.
- Supersedes in part [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]] and
  [[Knowledge/CRATOR/05_Decisions/ADR-048 - Final Answers Without Review|ADR-048]] (the table below says which
  statements). Everything else in them stands: settled rows, the lone mark, the smear test, no flags.

## Context

The owner, 22 December 2026: "We decided that when students marked two more than two bubbles and crossed one or two of
them, then the student won't get the answer, but, now the higher ups are saying that give the students the marks, don't
take the crossed option only take the filled circle, this is even when two, three or four bubbles are filled and 3 are
crossed. On the other hand if two bubbles are filled fully then select both. This rule also means that if the student has
marked a darker answer and the other 3 are light, then give the prefrence to the dark." And on a sheet answered with
pencil ticks: "in the tics it did some wrong". And: "Rest should be same."

Nobody reviews the answers (ADR-048), so an extra letter is final and costs the student the mark. In 2.6.3 extra letters
came from:

- **Crossed fills.** A bubble that passed the fill test was never looked at for a cross, by the workbook's case D25 and the
  owner's answer of 7 November ("Both: AC"). This was about three quarters of the wrong answers found.
- **Three or more marks.** From 1 November every mark whose darkest ink reached half the row's darkest counted. A thin
  ring drawn around each option has ink as dark as a fill, so a student who outlined every bubble and filled one got ABCD.
- **Ticks.** The long tail of a tick ends in the next option, or in the row above or below, and counted there. Tiny dots
  and dashes beside a tick counted too.

Three questions were put to the owner with pictures:

| Question | Answer |
|---|---|
| Eight pairs of fills, the second one 90, 84, 81, 81, 72, 69, 65 and 56% as filled as the first: in which does only the dark one count? | "Only 7 and 8": 65% and 56%. Down to 69% both count. |
| Is one straight line through a filled bubble, sticking out on both sides, a cross? | Yes. |
| The only filled bubble is crossed and nothing else is marked: still the answer? | Yes. |

## Decision

1. **A crossed-out fill does not count beside a real mark that is not crossed**, however many are crossed. Crossed out: an
   X, a star or a scribble whose lines stick out of the bubble, or one line that sticks out on both sides; in pen also
   a small X drawn right beside or above the fill, when it is clear whose it is, and an X in the same pen that shows only
   short ends. No cross: a pen's tail on one side; the ends of the strokes a fill is made of; loops that swing out of it;
   short ends that the student's other answers on the sheet show too. **When in doubt both fills count.**
2. **A cross changes nothing** when the crossed bubble is the question's only mark, when every mark is crossed, or when
   nothing real stands beside it: a speck, the rest an eraser left (under half as dark) or a line running past. The row is
   then read as if nothing were crossed.
3. **The dark mark wins.** A mark counts beside a darker one only when it is at least 0.67 as filled (`LIGHTER`), however
   many lighter ones there are. How filled: the mean darkness inside the printed ring, not the darkest ink. Marks alike all
   count: two full fills are AB, equal squiggles in every option ABCD. The 0.67 is about filled bubbles, as the owner's
   pictures were. A small ring, slim loop or blob beside a fill keeps the limit it had, 0.75 (`DRAWN_KEEP`), unless it
   shades the whole bubble at 0.67 as well. When every option is marked, at least two of them
   alike and none under 0.55 of the strongest (`EVERY_OPTION`), the whole row counts.
4. **A tick belongs to the bubble that holds its corner.** Its tail never counts in another option of its row, nor in the
   row above or below. Specks, dots and small light dashes beside a tick or a fill do not count. A full-size tick about as
   dark as the fill still counts beside it, as the workbook says (D17, D18).
5. **The rest as before**: rows the ordinary reader settles, a lone mark of any kind, the smear test for a doubtful pencil
   mark, 60% for two letters in pencil, no flags, the standard reading (Intelligence off), codes combined into one value.

### What it replaces

| Earlier statement | Where | Now |
|---|---|---|
| A fill with a cross or slash over it is that option, also beside another mark (D25 "both") | ADR-040 table and decision 4, its section of 7 November; ADR-048 decision 2 and "Crosses" | Rules 1 and 2. D09 and D11-D13 (the crossed fill alone) still give that option |
| Three or more marks at least half as dark as the darkest all count, whatever their shape | ADR-040 "Three or more marks"; ADR-047 decision 3; ADR-048 decision 4 | Rule 3. `MANY_SHARE` 0.5 is left for rows without a fill (squiggles and loops) and very pale rows |
| Fills count from 0.70 of the strongest, loose scribbles from 0.75, a solid fill always | ADR-040 decision 4 | 0.67 for every filled bubble, solid or not. 0.75 stays for drawn marks (rule 3) |
| Three or more letters keep the rule of 1 November | ADR-048, "Two letters" | Rule 3 comes first |

## The constants and their evidence

All in `src/engine/decide.py`, whose docstring is the policy and whose comments give each measurement; values as in
`ef6d63d`. "The key" is the engineer's answer key (next section), 555 clear questions. No person checked it, nor the rows with
two fills: AI models labelled the answers from the pictures and an examiner agent, also an AI, settled them.

| Constant | Value | Evidence |
|---|---|---|
| `LIGHTER` | 0.67 | The owner's pictures: 0.69 counts, 0.65 does not. The key, with the final code: 11 wrong at 0.64, **6 at 0.67**, 6 at 0.70. With the first version 17 at 0.62 and 18 at 0.72 |
| `DRAWN_KEEP` | 0.75, or 0.67 over the whole bubble (`Mark.cover`) | Between the two limits, the 8 small marks that were no answers shade 0.36-0.61 as much over the whole bubble, the 4 that were answers 0.71-0.90 |
| `EVERY_OPTION` | 0.55 | In 13 batches every row it adds is on the sheet of a student who marks everything. In clear single answers with something in every other option the weakest mark is at most 0.53 |
| `STRIKE_REACH`, `STRIKE_OUT`, `STRIKE_OPPOSITE` | two lines at least 0.28 ring radii long, tips 1.1 radii from the middle, at least 120 degrees apart | 3,975 rows with two fills, about 1,600 with a crossed one: a reach of 0.24-0.33, 1.0-1.2 radii out and 100-135 degrees turn 0 to 11 rows and none reads more of them right. 1,688 of the rows were looked at and settled; the 2,287 that no version read differently count as right |
| `STRIKE_LONG`, `STRIKE_NEAR`, `STRIKE_LEAST` | a line of 0.35 over a small blot need only reach 0.8 radii; looked for from a darkness of 100 | Small crossed blots measure 113-174; ticks and zigzags, whose lines leave the bubble too, at most 93 |
| `STRIKE_HOLE` | enclosed paper up to 0.25 of a bubble is part of the fill | The loops of a careless fill are no lines |
| `HATCH_*` | the ends run along the strokes, as in the row's other fill, or in pencil plainly by themselves | An X in pencil over a fill has a grain of at most 0.35; plain hatching starts at 0.40 |
| `END_*`, `OWN_FILLS` | short ends: three of 0.17 or two of 0.28 radii, tips 0.9 out, twice as long as the cleanest fill's | Pen only, two or more fills in the row, and at most one in eight of up to 16 single answers of the sheet shows such ends |
| `SPRAWL` | a scribble-out of 1.9 bubbles | Less certain, as are short ends and an X that touches the fill (`SPOILT`): they count only beside a mark at least 0.67 as filled |
| `SCRIBBLE_FILL` | 85 | A lighter fill is never left out as crossed. The lightest real crossed fill measured 103 in 13 batches; ticks between tails, squiggles and dirt 61-84 |
| `CROSSED_SHARE`, `SOLID_DOT` | 0.5, 20 | What is a real mark beside a crossed one: a rubbed rest is paler. In 27 rows of 13 batches a pen-rest dot stood beside a crossed answer, all shading 2-6; a student who answers with small solid spots shades more |
| `CROSSLET_*` | a small X beside or above the fill, in pen, its middle 0.9-1.9 radii away. Looked for only inside the bubbles' windows, where the print is known; the widest circle (0.45) counts only for ink joined to the fill | Of 2,196 rows with two honest fills in pen none is misread (in pencil 5 were) |
| `TICK_BESIDE_FILL`, `TICK_DRAWN`, `TICK_SHADE` | 0.45 when the tick is drawn full size, else 0.67 | Of 20 small tick-shaped marks between the two limits none was a tick |
| `SPECK_SHARE` | 0.37 of the largest mark's ink | Rows without a fill; another tick always counts |
| `CORNER_*`, `TAIL_*`, `SIDE_ARM` | the tick's corner, its short arm and its tail | They do not move the key at all: they rest on drawn cases and a few real rows (8 in the first round) |
| `INNER_*` | a pen X inside a paler fill | Drawn cases only: no real one, and no false one, was found in 13 batches |

## How it was measured

- **The keys.** An examiner built two answer keys from all 22 of the owner's batches, no sheet in both. Each question was
  labelled from its picture, blind, by two AI models, and the examiner, an AI agent too, settled the differences (in 87
  questions of the hidden key it also stood in for one of the two). **No person checked the labels.** The main session, an AI
  as well, read 45 blind and agreed on 39 (on all 30 where both were sure). The engineer worked with the first key only. A
  few kinds of mark found while making the second were passed on without naming the questions; those five questions are
  scored on their own.
- **The engineer's key** (636 questions, 518 sheets; 555 clear, 25 borderline, 56 ambiguous), clear questions, 2.6.3
  against the first version and the final one: 447 right and 108 wrong, 547 and 8, **549 and 6** (the second version the same).
- **The hidden key** (853 questions, 730 sheets; 738 clear, 28 borderline, 87 ambiguous), clear questions:

  | | Right | Wrong | Weighted |
  |---|---|---|---|
  | 2.6.3 | 588 | 150 | 97.31% |
  | First version, `8903a8d` | 719 | 19 | 99.64% |
  | Final, `ef6d63d` | 725 | 13 | 99.69% |

  Weighted: each kind of mark counted as often as it occurs in the 22 batches. It rests on few questions of each kind, so read
  it as a rough size. **Only the first version's score is blind**: mistakes found with this key were used for the second round.
  Of the 13 still wrong, two were right in 2.6.3.
- **Every answer of all 22 batches, old against new** (2.6.3 against the final commit, `ef6d63d`). 23,651 sheets, 719,078
  answers. 2,205 answers on 1,307 sheets change: 2,129 lose letters, 54 gain letters, 21 change letter, 1 becomes blank (a
  faint line). 32 of them are Paper Type. Answers with several letters: 4,937 before, 2,954 after. Status, flags, the standard
  reading and the barcodes are the same on every sheet. By the verdicts below 2,061 of the changes are right, 93 unsure and
  51 wrong. Against `6850a88` exactly two answers differ, the two the third round mends.
- **The review of the changed answers, and the second round.** Three AI reviewers who had not written the code judged
  all 2,183 answers that `8903a8d` changed, without knowing which answer was new: the new one right in 2,006, wrong in 53, both
  wrong in 32, 92 cannot be told; 97.4% of the clear ones. They agree with the keys on 235 of 237 shared questions. Another went
  through 2,470 unchanged answers with several letters: 2,064 plainly right, 265 borderline, 141 wrong, 75 of those missed
  crosses. The worst mistakes were honest hatched fills taken for crossed, and an erased rest beating such a fill.
  `6850a88` keeps 2,003 of the 2,006 right changes (three turn back to the two letters of 2.6.3), repairs 27 of the 85
  mistakes (19 of those left follow the owner's 0.67) and 49 of the 141, among them 41 of the 75 crosses. No unchanged answer
  on that list became a wrong one, and 9 more answers of the 102,514 open rows differ from the first version. The task master
  (the main session) judged the 103 answers that differ between the two versions. In all, of the 2,207 answers that `6850a88`
  changes against 2.6.3, 2,061 are right, 94 unsure and 52 wrong. **No person checked these verdicts.**
- **The third round.** Two of the answers looked at in the second version had lost an honest letter to the search for a small
  X beside a fill. (1) Beyond the outermost bubbles' windows the print is unknown and was counted as ink, so a pen ring round
  the letter printed beside a bubble met it in four strokes, as an X does (EBDL0060142, a Paper Type). Now nothing is looked
  for out there. (2) The widest of the search circles is meant for an X stuck to the fill and also took a squiggle standing
  apart (GBDL0071256 question 19). Now it counts only for ink joined to the fill. In the engineer's run over the open rows
  and the Paper Type rows of all 22 batches exactly these two answers change, and both keys score as before. Rings drawn
  round the number printed beside A, with A and B filled: 148 of 450 lost the A before, 2 now.
- **Drawn cases** (`tests/decide_cases.py`): the workbook's cases with D25 (a crossed fill beside a tick) now the tick, plus
  S01-S12 (crossed out), L01-L07 (the dark mark), T01-T06 (ticks), H01-H10 (fills that look crossed, small and short crosses,
  rests beside a crossed fill, a squiggle above a fill, a ring round the printed number), K01-K02 (small marks), each with
  its near misses that must not change; X10 and X11 (a dark fill beside lighter marks in two or three options) now read the
  dark one. Every case drawn 18 times: 2,218 of 2,250 rows right (on the same pages the second version 2,195, the first
  2,132, 2.6.3 1,909).
- **Speed.** The reading time was not measured, because the PC was busy with other work. A rough figure for processor time
  only, from the engineer's harness and not a benchmark: the open rows of one MBDL001 sheet took about 23.5 ms with `6850a88`
  and 18 ms before that round.

## Alternatives rejected

- **0.75 as the limit for "lighter".** It was the first proposal. The owner's pictures put the limit between 0.65 and 0.69.
- **Keeping the darkest ink as the measure.** A thin dark ring or a dot then equals a full fill, which is how the outlined
  circles became ABCD. The mean inside the ring compares fairly.
- **0.67 alone, without the exception for a row with every option marked.** Students who mark everything never press evenly,
  so their rows would lose one or two letters at random.
- **A cross counts only when it is a clear X.** The owner answered that one line sticking out on both sides is a cross.
- **Any line sticking out is a cross.** A pen's tail leaves a good answer too, on one side only.
- **The less certain signs everywhere.** Short ends, an X that touches the fill and big scribbles also occur on plain answers,
  so they need a mark about as filled beside them.
- **Short ends in pencil, an X beside a fill in pencil, a V above a fill.** Each cost honest second answers.
- **"This student crosses every answer" as a reason to ignore a plain cross.** On the batches 4 right answers were lost and none
  won, so only short ends are compared with the student's other answers.
- **A tick beside a fill from 0.75 of its darkness instead of 0.45.** 12 more rows read right, but real ticks were lost, and the
  owner said "Rest should be same". The tick keeps its limits.
- **0.67 for small drawn marks too.** The first version did so and counted small rings and blobs that were no answers.
- **A bubble filled again over its cross counts beside a clean fill.** Careful scribble-outs look the same, so it counts only
  beside a plainly crossed one.

## Known limits

- **A cross whose ends do not come out of the bubble is not seen**, whether the fill is dark or pale. A dark X drawn in pen over
  a pencil fill is the one exception (`INNER_*`). Drawn crosses on the sheet of a student who fills neatly, 80 of each, by how
  far the lines reach (1.0 is the bubble's edge), read with `ef6d63d` (`6850a88` gives the same):

  | Reach | 1.0 | 1.1 | 1.2 | 1.3 | 1.4 |
  |---|---|---|---|---|---|
  | X, pen | 0 | 47 | 80 | 80 | 80 |
  | X, pencil (the X darker than the fill) | 0 | 38 | 80 | 80 | 80 |
  | One line, pen | 0 | 1 | 36 | 80 | 80 |
  | One line, pencil | 0 | 0 | 15 | 80 | 80 |

  On one and the same set of drawn pages an X in pen reaching 1.1 was seen 1 time in 60 by the first version, 34 by the second.
- **Short ends by a student who fills untidily** are left alone: both count.
- **A sheet whose every fill has long ends on both sides, not hatched.** The plain cross test does not look at the student's
  other answers. Drawn so, with nobody crossing anything, a neat fill beside one with ends at 1.4 radii reads as the neat one
  alone, every time; two fills with X-shaped ends at 1.2 read as one letter in 40 of 80 rows in pen and 12 of 80 in pencil. No
  real sheet like it is known: see "Alternatives rejected".
- **A small X beside a bubble.** In pencil it is mostly missed (drawn: 0 to 14 of 80 seen). In pen it depends on the place.
  Drawn in three sizes, 80 of each, read with `ef6d63d`; the distance is from the middle of the crossed bubble, in ring radii:

  | Where the small X stands | Seen, of 80 |
  |---|---|
  | Straight above, 1.4-1.75 away | 60-70 |
  | Above and a little to the side (1.3 away) | 58-65 |
  | Towards an empty option of the row, 1.4-1.6 away | 51-80 |
  | On the outer side of the first or last option, 1.4-1.6 away | 38-76 (`6850a88`: 61-80) |
  | The same, 1.8 away | 0-18 (`6850a88`: 46-77) |
  | Touching the bubble, straight above or at the side (1.2) | 0 |
  | Straight above, 2.0 away | 4-16 |
  | Between two filled neighbours, 1.2-1.4 away | 2-23, and in 2-12 the wrong one of the two was left out |

  The outer side is the price of the third round's limit; in the engineer's run no answer of the 22 batches is lost by it.
  On the owner's sheets 11 of the 25 small X the review found missing are now read.
- **Some squiggles beside a fill are still taken for an X** (in pen), and an honest second answer is then lost. The third round
  stopped only the ones that stand apart from the fill and were caught by the widest circle.
- **Paper Type: a filled bubble could be taken for clean print.** In 2.7.0 and 2.6.3; fixed in 2.8.0 (see "Correction: blocks
  of few rows").
- **Near two thirds** the answer can fall either way: 25 questions of the engineer's key lie within 0.03 of the limit.
- **An evenly rubbed answer** can pass for a light fill, and a light fill for a rubbed one. 1 of the 15 on the review's second
  list was repaired.
- **A tick beside a fill** has three limits (its size, its darkness, and 60% for pencil), so a tick that looks dark to the eye
  can still stay out. The Second mark pictures show one that does. Kept on purpose.
- **Kinds still read wrong**, from the review of the changed answers: one line across all options, letters written in the
  circles, circles only outlined, red writing over the sheet, something in every option, and light fills left out beside dark
  ones by the owner's 0.67.

## Correction: blocks of few rows (23 December 2026)

Fixed in 2.8.0 (`0869cbe`; found while 2.7.0 was checked). SilverZone only, like the rest of this decision.

A column's clean level is its third lightest bubble (`CLEAN_RANK` 3), but it cannot be more than the number of rows. Paper Type has
two rows, so it was the darker of the two: a filled bubble became the clean print the others were compared with, and the answer came
out blank or with the wrong letter. In blocks of fewer than five rows (`FEW_ROWS` in `src/engine/decide.py`):

1. The clean level of a column is its lightest bubble.
2. The clean print comes from a larger block of the same page that has the same options and bubbles of the same size (Paper Type:
   the questions), when both show the same print or when the block's own lightest bubbles are marked too. What the rows of an
   option have in common shows both.
3. When the page has no such block, the ordinary reading stands, as for Absent and the streams.

Blocks of five rows and more are read by the same expressions as before. The ordinary reading, the status and the issues do not
use this code.

Checked on all 22 batches (23,651 sheets; 41 error sheets never get here; 1,298,550 values: 50 questions, Paper Type, streams,
Absent) against 2.7.0: 69 values change, all Paper Type, on 54 sheets; 44 of them were blank. Looked at in the pictures by the
engineer and by the task master, by no person of the company: 50 right, 4 wrong, 15 that nobody can
decide (letters written in every circle, a speck, another form). The sheet of the other form, DBDL0050217, is an error in 2.8.0
([[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]), so its value is only in the record, not in the result files. Of the 4 wrong ones, 2 were right before (HBDL0070718 `A` to `ABC`,
TBDL0020322 `B` to `AB`): these are the marking rules above, which now see the lighter marks there. EBDL0060142 stays `AB`.

Still blank although something is marked: DBDL0060659 (a ring round the printed letter), EBDL0070564 (the printed letter filled,
not its bubble), MBDL0011223 (letters written in every circle), EBDL0071182 (a tick whose corner lies left of A).

Tests: `tests/test_decide_small_blocks.py`.

## Consequences

- Students who crossed out an answer get the marks for the one they left. The result files hold far fewer answers with
  several letters.
- **Batches read earlier keep their answers.** Opening, saving or grading a batch does not read it again. To apply the new
  rules, read the scans again; without the AI this costs nothing. AI's handwriting and corrected values are not carried into
  the new batch, so the Guide warns before **Replace it**.
- **A code that is not combined into one value is read by these rules**, as it was by the earlier ones. The owner's template
  leaves Paper Type uncombined, so a crossed or lighter paper type is now left out too.
- The Second mark pictures under Decide: eight examples, two of them "both" (two full fills; a fill a little lighter), six
  "one" (`web/src/components/second-mark/examples.json`, made by the engine and checked by `tests/test_second_mark.py`).
- The Guide states the rules once (*Decide: which marks count*, `drawer-decide-rules`); the other chapters link to it.

## Related code and notes

`src/engine/decide.py` (`_outline`, `_struck`, `_hatched`, `_short_ends`, `_own_fills`, `_crosslets`, `_real`, `_corner`, `_foreign`, `_lighter`, `_donor`, `_choose`),
`src/engine/marks.py`, `src/tools/make_second_mark_examples.py`, `web/src/components/SecondMark.tsx`,
`tests/decide_cases.py`, `tests/test_decide_policy.py`, `tests/test_circle_reading.py`, `tests/test_second_mark.py`; Guide
sections `drawer-decide-rules`, `process-reading`, `troubleshooting-crossed-out`, `troubleshooting-old-answers`;
[[Knowledge/CRATOR/06_Challenges/Decide Policy Challenges|Decide Policy Challenges]].
