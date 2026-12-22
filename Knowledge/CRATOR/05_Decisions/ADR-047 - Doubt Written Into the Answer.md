---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-04
tags: [crator, decision/adr, accuracy, omr, decide, review, erp, silverzone-only]
---

# ADR-047: Decide writes doubt into the answer (BC); crosses count

- **Superseded on 7 November 2026 by [[Knowledge/CRATOR/05_Decisions/ADR-048 - Final Answers Without Review|ADR-048]]** (no review any more: a doubtful mark is judged by its
  pencil lines, a cross beside an answer cancels, no flags); its lone cross and decisions 3-4 stand. Never released.
  Decision 3 (the third-mark rule) is superseded by [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]
  (22 December 2026).
- Status: built and tested in source on 4 November 2026 (owner's third round of that day, after testing the changes of
  [[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046]] on MBDL001 with Intelligence
  on). SilverZone only: the main CRATOR has no Decide policy (`Update_this.md`, "Do not port").
- Supersedes decision 4 of ADR-046 (a doubtful second mark flagged with the rules' answer) and the workbook's cross
  rule in [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]] (a cross cancels).

## Context

The owner tested ADR-046 on MBDL001 (2,727 sheets) with Intelligence on: 71 sheets to review (20 hand-filled spare
sheets without barcodes, 51 with 65 doubtful second marks).

- **The review is done in the ERP, not in CRATOR.** "silverzone doesn't fix the review in CRATOR, it does it in its
  own ERP, based on filters like, More than 4 bubbles marked, 3,2 etc. So in the excel it should have been BC. So that
  it gets flagged in the ERP" (MBDL0010344 Q16: a dark B and a box drawn and scribbled in C, written *B*). A CRATOR
  flag never reaches the ERP; only the number of letters in a cell does.
- **Crosses.** "we are flagging and marking for review the bubbles which are clearly light marked, but we are not
  flagging or taking into account the bubbles which are crossed." The workbook cancelled a cross; Decide wrote the
  other answer alone, or a blank.
- **The third-mark rule.** MBDL0010112 Q7 (grey A, dark B, a pen-rest dot in C): "if there is our rule that if there
  is even a single mark on the third bubble we will consider all then why are we still ignoring?" The rule chosen on
  1 November counts a third mark at least half as dark as the darkest; the dot is a quarter as dark.

## Findings (owner's batches, read only; every changed answer looked at on crops kept outside the repository)

- **The 65 doubtful MBDL001 questions** (ADR-046's flag): about 16 real double marks (two fills, a fill and a dark
  scribble), about 35 grey fills that look erased but are dark enough that a person should decide, 7 loops drawn in
  another bubble beside a fill, 5 with a cross drawn over the left-out bubble.
- **Crosses:** 31 MBDL001 questions held a mark classified as a cross; about 14 are real crosses (an X over a bubble,
  nearly always beside a filled answer: a choice crossed out and another filled), one a lone cross (MBDL0011805 Q20);
  the rest eraser residue whose strokes happen to cross (peaks mostly 32-65, three at 73-87). Real crosses peak at
  115-219; the pencil crosses of `inputs/Input_2.jpeg` at 85-119. EBSR002 5, EBSR125 3, RBSR018 0.
- **Drawn marks left out silently** (peak at least 0.6 of the answer's, not a fill or dense scribble; MBDL001 80):
  about 25 loops, rings and arcs beside a solid fill (the owner's rule of 27 October: fill only), about 15 erasures and
  strays, and real misses: a ring scribble darker than the faint smudge kept as the answer (MBDL0011819 Q15 read *D*),
  more such pairs from students who mark faintly (MBDL0011781 Q10 and Q15, MBDL0011798 Q28), circles with an X
  through them (MBDL0010443 Q29, MBDL0010765 Q22), an X over a scribble, ticks and zigzags the shape tests missed. On
  the pen batches nearly all are empty rings drawn beside a solid pen fill (EBSR125 0758: nine questions).
- **A circle fit cannot tell a loop or arc from the rest:** short arcs, "U" and "∩" shapes and leaf-shaped loops fail it.
  An X in a mark can be found: the cross test without its ink share (an X over a circle holds under 85% of the ink).
- **The literal third-mark rule** would put 3-4 letters in 386 MBDL001 questions on 248 sheets (EBSR002 27, EBSR125 29,
  RBSR018 12), nearly all faint eraser residue beside a re-filled answer.
- **A lone faint mark** (an erased scribble, a pencil speck) in an otherwise empty question is the answer under the
  workbook (erasure residue selects) and the owner's rule of 27 October (a lone dot counts); the standard reading
  writes it blank; neither flags it. MBDL001 Q1-25: 24 such questions. A plain "faint = blank" cut would also blank
  real light-pencil answers (81 faint lone fills on MBDL001).

## Decision (owner, 4 November 2026)

1. **Doubt is written into the answer** (`decide._lighter`, `PageDecider.decide`): a mark the rules leave out beside
   their answer though its peak is at least `DOUBT_SHARE` 0.6 of the answer's is added to the answer (*B* with a lighter
   *C* is *BC*): a fill or dense scribble always; any other drawn mark when the answer is not a solid fill (strength
   under `SOLID_FILL`). A loop, ring or arc beside a solid fill, a dot and a line stay out (27 October). The question
   is flagged "Multiple marks: BC; C is lighter and may have been erased".
2. **A cross counts** ("BC" chosen; "C (count it)" for a lone cross): `_choose` keeps a cross as it keeps a tick (peak
   at least `STROKE_FLOOR` 70 and, beside a fill, `STROKE_BESIDE_FILL` 0.45 of the fill's darkness); fainter crosses
   are eraser residue and stay out. An X drawn over a circle or a scribble counts the same way (`Mark.crossed`: the
   cross test with no ink share, upright or flat). Beside an answer: "Multiple marks: BC; C is crossed out"; alone:
   "Unclear mark: C is crossed out; read as the answer". A scribble alone whose strokes cross is not called crossed.
3. **The third-mark rule stays** "only real marks" (owner: "Only real marks (Recommended)"); a doubtful lighter mark
   reaches the ERP by decision 1 anyway (MBDL0010112 Q7 is *AB*).
4. **A lone faint mark keeps the workbook rule** (owner: "Keep the workbook rule"): no change.
5. The CRATOR flag stays on every widened answer (the 9th field-stats value names the letters for the message).

## Validation

Old (`86157a2`, ADR-046) against new, the owner's templates (MBDL `mbdl0012332` as he saved it, EBSR `ebsr0021278-2`),
the intelligent reading; the standard reading is unchanged on every sheet:

| Batch | Answers that gain a letter | Sheets | Lighter mark | Crossed (lone) | To review, Intelligence on |
|---|---|---|---|---|---|
| MBDL001 (2,727) | 115 | 88 | 89 | 26 (2) | 71 → 108 (20 of them spare sheets without barcodes) |
| EBSR002 (1,289) | 26 | 17 | 19 | 7 | |
| EBSR125 (447) | 14 | 14 | 11 | 3 | |
| RBSR018 (543) | 10 | 10 | 10 | 0 | |

- No answer loses a letter and none changes silently; every added letter is flagged. The ERP already received 797
  questions with two or more letters on MBDL001 (365 sheets); this adds 115.
- The owner's sheets in the result file: MBDL0010012 Q6 *AB*, Q12 *AD*; MBDL0010112 Q7 *AB*, Q8 *AC*; MBDL0010344 Q16
  *BC*; MBDL0010426 Q1 and Q3 *BC* (crossed C); MBDL0010443 Q29 *BC* (circle with an X); MBDL0011805 Q20 *C* (lone
  cross); MBDL0011819 Q15 *BD*.
- Speed: a whole MBDL001 batch (12 processes x 2 threads), old and new alternated three times: 14.89 s both.
- The Second mark examples table (`src/tools/make_second_mark_examples.py`) is unchanged, under 12 scan variants.
- Known gaps, left as they are: an X crossing well off the bubble's centre over a scribble (MBDL0010062 Q30) and two
  ticks the tick test misses (MBDL0010739 Q2, MBDL0012301 Q16) beside a solid fill stay out unflagged; a zigzag over a
  bubble is called "crossed out".
- Tests: `tests/test_circle_reading.py` (the doubtful mark written and flagged, crosses alone and beside a fill, an X
  over a circle, a darker drawn mark beside a faint answer, the messages); `tests/test_decide_policy.py` (workbook
  cases D05 and D10 now *A*, D19 *AB*; a lighter letter written and flagged counts as right; Input_2's nine crosses
  read *A*, straight and skewed, on drawn templates); `tests/test_generic_api.py` and
  `tests/test_current_omr_samples.py` (the repository scan Input_2 now needs review: its nine lone crosses are read
  and flagged).
