---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-12-22
tags: [crator, decision/adr, accuracy, omr, decide, review, smear-test, silverzone-only]
---

# ADR-048: Decide gives final answers without review; a doubtful mark is judged by its pencil lines

- Status: built and tested in source on 7 November 2026. SilverZone only (the main CRATOR has no Decide policy).
- **Superseded in part on 22 December 2026 by [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]**: "a
  filled bubble with an X over it is a fill" (decision 2, and "Both: AC" under Crosses) and the third-mark rule
  (decision 4, and "three or more letters keep the rule of 1 November"). The smear test, the 60% for two letters in
  pencil, the lone mark and the absence of flags stand.
- Supersedes [[Knowledge/CRATOR/05_Decisions/ADR-047 - Doubt Written Into the Answer|ADR-047]] decisions 1 (doubt
  written as two letters), 2 (a cross beside an answer counts; an X drawn over a circle counts) and 5 (the CRATOR flag);
  keeps its lone cross (decision 2) and decisions 3-4. Builds on
  [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]] and
  [[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046]].

## Context

- **No review any more.** Owner, 7 November 2026: "from this year we are dropping the review from the ERP too. only the
  sheets with no barcode and other will be done by the team." ADR-047 wrote a doubtful second mark into the answer (BC)
  so that the ERP's checking team would decide; with nobody checking, BC is final and marks the student wrong. The
  CRATOR flag on decided answers is dropped ("yes drop it").
- **Erasures.** The owner asked whether heavy erasures are close to the answer's darkness. They are: the answer is a
  solid fill and a heavily erased one keeps 60-80% of its darkest tenth (MBDL0010112 Q7: 73%), the same range as real
  lighter second answers (MBDL0010012 Q6: 73%). What differs is the look: an eraser smears the pencil lines (soft
  edges, thinned ink); a real mark keeps sharp lines. Owner: "make the smeared test and test it".
- **Crosses.** Owner: a cross beside a filled answer gives only the fill (every real case looked at was a change of
  mind); a lone cross stays the answer; a filled bubble with an X over it beside another fill stays a fill ("Both: AC
  (workbook)"). Sheets with many erased answers are not sent to the team ("No"; MBDL001: MBDL0010112 13 of 25, 9
  sheets 5-9, 90% none).

## The smear test (measured on the owner's batches, read only; crops kept outside the repository)

- Labelled by eye: MBDL001's 89 doubtful marks (27 real second answers, 26 erasures, 12 loops, 5 crosses, 19 that
  cannot be told by eye: whole sheets marked faintly, two similar grey marks) and its 140 second fills counted today at
  up to 0.85 of the answer (91 real, 10 erasures, 3 crossed, 36 cannot be told).
- Measures of a mark, from the darkness above print that the policy reads (`decide._smear`): its mean ink over the
  inked core; its edge, the mean gradient around its dark part (at least half its peak) per peak; its crisp edge, the
  90th percentile of that gradient. Single measures (real against erased): mean ink relative to the answer 0.93,
  edge 0.88; edge sharpness and hollowness do not tell loops apart (loops are drawn with sharp lines).
- The rule (`_sharp`): edge / the answer's + 1.677 x mean ink / the answer's + 0.855 x crisp edge >= 3.437. Fitted on
  154 marks judged by eye (118 real, 36 erased): 93% right leaving each mark out in turn, 94% fitted.
- **Which marks it judges** (`_lighter`): a fill left out beside the answer with a peak at least 0.6 of the answer's;
  a drawn mark that dark beside an answer that is not a solid fill, shading its bubble at least `DRAWN_SHADE` 40 (the
  loop scribbles that were real answers 42-81; single arcs, curls, faint circles and smeared erasures 8-39). A loop,
  ring or arc beside a solid fill stays out without the test (27 October rule).
- **Pencil only** (`PEN_PEAK` 215): beside an answer as dark as pen the doubtful mark stays out: pen cannot be erased,
  so it is a scribbled-out mark, a stray stroke or a blot (EBSR002 1086: A scribbled out in three questions). Pencil
  answers on MBDL001 peak at most 208, pen answers from 224. Without this guard 7 of 9 pen-batch changes looked at were
  wrong.
- Second fills the rules already count are not tested: there the test fixed 8 and broke 3 on in-sample labels, too
  little evidence to change them.

## Decision

1. A doubtful mark (as above) counts when the smear test calls it sharp and is left out otherwise; no flag.
2. A cross (`cancel`) beside any other mark cancels its bubble (the workbook); a cross that is the question's only mark
   is its answer when its peak reaches `STROKE_FLOOR`. A filled bubble with an X over it is a fill (the workbook).
3. Decided answers raise no flag in the intelligent reading (`assemble`: a required blank only). Rows the policy cannot
   judge (Absent, streams) keep the standard reading's flags; the owner has those fields' flags off.
4. Kept: the third-mark rule ("only real marks", 1 November) and the lone-mark rule (an erased mark or dot alone is the
   answer).

## Validation

Old (`86157a2`, ADR-046, the source the owner tested) against new, his templates (MBDL `mbdl0012332`, EBSR
`ebsr0021278-2`), intelligent reading; the standard reading is unchanged on every sheet. Every changed answer was
looked at:

| Batch | Answers changed | Right | Wrong | Cannot be told by eye |
|---|---|---|---|---|
| MBDL001 (2,727) | 41 (2 lone crosses) | 26 | 5 | 9 (and MBDL0011819 Q15 BD, where D is a smudge: neither reading right) |
| EBSR002 (1,289) | 2 | 0 | 0 | 2 |
| EBSR125 (447) | 3 | 2 | 1 | 0 |
| RBSR018 (543) | 2 | 0 | 1 | 1 |

- MBDL001 with Intelligence on: 71 sheets to review → 20 (the hand-filled spare sheets without barcodes). Batch time
  unchanged: 16.0 s old and new (12 processes x 2 threads, alternated three times).
- Right: MBDL0010012 Q6 *AB* and Q12 *AD*, MBDL0010344 Q16 *BC*, MBDL0011781 Q10, Q11, Q15, MBDL0011798 Q28 and
  other real lighter second answers; the lone crosses MBDL0011805 Q20 and MBDL0011576 Q40.
- Wrong: two loops classified as fills (MBDL0011165 Q23, MBDL0011835 Q18) and three erasures called sharp
  (MBDL0011247 Q18, MBDL0011842 Q2, MBDL0011869 Q38, the last on an unused question); EBSR125 0080 Q25 (a pen hook
  beside a grey fill), RBSR018 0238 Q20 (a smudge).
- Left as before, by the test, the 26 erasures and the scribbled-out pen marks of the doubtful set.
- Tests: `tests/test_circle_reading.py` (the smear test on a sharp and a smeared mark, which marks are doubtful,
  crosses, a sharp partial fill beside a pencil and beside a pen answer on a page, no flags); `tests/test_decide_policy.py`
  (workbook D05 and D10 *A*, D19 *A*, every case matched exactly, no flags); `tests/decide_cases.py`;
  `tests/test_generic_api.py` and `tests/test_current_omr_samples.py` (Input_2's nine lone crosses read *A*, the
  sheet OK).

## Two letters: 60% of the darker (8 November 2026)

The owner saw MBDL0011819 Q15 read *BD* (a faint smudge in D kept as "the fill", then a ring scribble in B added
beside it) and proposed measuring every mark against the darkest one: "60% of 90%". Measured on MBDL001 Q1-25 (11,255
answered questions): 52 answers hold a mark under 0.6 as dark as the darkest kept one. In the 24 two-letter answers the
fainter mark was an erasure, a stray stroke, a pen-rest dot or handwriting read as a tick in about 19, a real answer in
none; in the 28 answers of three or four letters dropping would break about 15 (students who scribble in every option,
whose marks run 50-60% of each other: the rule of 1 November counts them all). Owner: two letters only ("yes do it").

- `decide._pair`, `PAIR_SHARE` 0.6: an answer of exactly two letters keeps only the darker when the fainter mark's peak is
  under 0.6 of the darker's; not beside a pen-dark answer (`PEN_PEAK`: EBSR002 0984 Q13, a real pen tick beside a pen
  fill, stays *CD*). Three or more letters keep the rule of 1 November.
- It overrides the workbook's "fill + tick: both" for a tick drawn under 0.6 as dark as the fill: on the owner's batches
  every such "tick" was handwriting run into a bubble, an arc or a smudge. The Second mark pictures' tick is drawn that
  light, so their Decide outcome for it is now "Fill only" (`second-mark/examples.json`, Guide); the workbook cases
  D17-D18 (ticks as dark as the fill) still read *AB*.
- Old (ADR-048 as committed, `633563f`) against new, every change looked at: MBDL001 24 (20 right, 1 wrong both ways:
  MBDL0011797 Q1, a light tick in A and a stray line in D, *AD* → *D*; 1 cannot be told; 2 on unused questions),
  EBSR002 1 (right: pen-rest dots), EBSR125 3 (1 right: a shadow; 2 cannot be told: light pen ticks of a student who
  answers with ticks), RBSR018 0. MBDL0011819 Q15 now reads *B*. The standard reading is unchanged.
