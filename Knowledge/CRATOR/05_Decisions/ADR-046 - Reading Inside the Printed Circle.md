---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-04
tags: [crator, decision/adr, accuracy, omr, reading, review, flags, decide]
---

# ADR-046: Drawer templates read inside the printed circle; faint and doubtful marks are shown; alike blank questions are never unclear

- Status: built and tested in source on 4 November 2026 (owner's second round of that day, after testing the
  changes of [[Knowledge/CRATOR/05_Decisions/ADR-045 - Field Review Flag and Unclear-mark Sensitivity 10|ADR-045]]).
  Items 24-25 of `Update_this.md` are for the main CRATOR; the Decide parts are SilverZone only.
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]],
  [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]],
  [[Knowledge/CRATOR/05_Decisions/ADR-044 - Intelligence Switch|ADR-044]], ADR-045 (whose default 10 it takes back).

## Context

The owner tested the ADR-045 build on MBDL001 (2,727 sheets) the same evening:

- **MBDL0010012, Intelligence on:** Q6 (A lighter, B dark) read B; Q12 (A, and a dark partial fill in D) read A.
  "This cannot happen as this will cause problem." The policy keeps a second fill only at 70% of the strongest
  fill's strength (or a solid 120); a very dark neighbour made a normal fill "weak". Their ink is 0.73 and 0.91 as
  dark as the answer's.
- **MBDL0010013, Intelligence off:** 19 dashed boxes, 15 of them blank questions. Light pencil (fills only 13-33
  grey levels below paper) put the page's line at about 239; blank questions' bubbles sat 9-10 from it, inside
  Unclear-mark sensitivity 10 (ADR-045's default, which had not been checked flag by flag).
- **MBDL0010016, Intelligence off:** erased answers beside the filled ones (Q1, Q2, Q20, Q23) were not flagged
  while Q3 was. "sometimes the light or the unclear doesn't detect ... This should not be a problem because this is
  a fundamental problem."
- The owner's diagnosis: "maybe all this is because our circles in templates are too big?" Then: "I think we need
  to fix the bubble size no matter the testing required by you"; "keep sensitive, i wanna identify all the problems";
  doubtful second marks: flagged with the rules' answer ("Yes"); sensitivity back to 8 ("yes and yes").

## Findings (measured on the owner's batches, read only)

- **The box is 1.38-1.44x the printed circle** (drawer auto-detect's `BOX_MARGIN` 0.22 gives 1.44; MBDL's boxes
  1.38). The circle is 41-48% of the box, so a full fill moves the box mean by less than half of its darkness. A
  radial profile of each block's cleaner bubbles finds the printed line at 0.32 (MBDL) and 0.30 (EBSR) of the box
  on every page; the engine's own ring search found MBDL's faint pink rings on 7% of blocks only.
- **Alignment is good:** where the ring is found, its centre is within 1.5 px of the box centre on 90% of blocks
  (MBDL; 2.5 px EBSR/RBSR), at most 3.5 px.
- **Inside the circle the separation roughly triples:** distance from the line, median for a one-answer question
  27 → 77 (MBDL), 31 → 95 (EBSR002) on the disc of 0.29 of the box; the ratio of disc to box distances is 2.89
  (MBDL) and 2.96 (EBSR002) with a narrow spread (p25-p75 2.63-3.19).
- **A smaller box is not the fix:** a 41 px box (the same centres) cut false unclear flags but changed ~100 answers
  both ways, and the Decide policy, whose geometry is relative to the box, read 51-122 answers blank.
- **Unclear blank questions:** every blank question flagged at 8 or 10 on the four batches had bubbles differing by
  at most 8.6 grey levels (median 4-5): nothing in them.
- **Left-out second marks (Decide), every one with ink at least 0.45 as dark as the answer looked at:** below 0.5
  nearly all erasure residue; from 0.55 real lighter fills (Q6, Q12 and about 20 more on MBDL001) mixed with
  crossed-out marks, loops drawn in a bubble and heavy erasures that the policy rightly leaves out. On the pen
  batches nearly all are crossed-out marks and loops.
- **Faint marks beside an answer:** empty bubbles stay within 5 grey levels (disc) of the page's clean level (p90);
  from about 10 below it they are visible erasures, smudges, dots and arcs. MBDL001: 56% of sheets have one beside
  some answer; EBSR002 27%.

## Decision

1. **Read inside the circle** (`src/engine/marks.py`, `_disc_means`, `reading.DISC`): a drawer template
   (`crator.source == "drawer"`; `runner.DRAWER_DISC` 0.30, set by `build_tuning_config`) reads each bubble's
   darkness on the disc of 0.30 of its box around the box centre, inside the printed line. Only the darkness stage
   of **Flag if strong** and of **Decide's standard reading** uses it (thresholds, marks, margins). Ignore it and
   Always flag keep the box (their rules are tuned to it), and so do the Decide policy (its "quiet" references,
   its settled test and answer for a settled row), the ring search and the centre-ink and Light marks looks.
   Designer templates (box = the circle) and legacy ones keep the box. Margins on the disc are divided by
   `DISC_MARGIN_SCALE` 2.9, so Unclear-mark sensitivity keeps its meaning. The disc's mean is summed from the
   page's integral image, rectangle by rectangle (`_disc_spans`; exactly the mean of the disc mask's pixels).
   **Nothing the box counted is dropped silently**: when the box's reading (its darkness, else its centre-ink
   look, else its Light marks look) marks a bubble the disc's reading does not, the question is unclear.
2. **Blank questions with alike bubbles are never unclear** (`BLANK_ALIKE` 10, box means; the 8th value of the
   engine's field stats, `assemble._stat` `alike`). Generic.
3. **Faint marks in Decide's standard reading** (`FAINT_BESIDE` 12): a bubble left unmarked at least 12 grey levels
   (disc) darker than the page's clean bubbles (their median) makes the question "Unclear mark", beside an answer
   or in a question read blank. Questions the policy answers only; the intelligent reading is not affected.
4. **Doubtful second marks in Decide's intelligent reading** (superseded the same day by [[Knowledge/CRATOR/05_Decisions/ADR-047 - Doubt Written Into the Answer|ADR-047]]: the mark is
   written with the answer, *BC*, because the team reviews in its ERP by the number of letters) (`decide.DOUBT_SHARE` 0.6, `PageDecider.doubtful`): a
   fill or dense scribble the policy leaves out beside its answer, with a peak at least 0.6 of the answer's, flags
   the question "Multiple marks: B kept; a lighter mark may also be an answer" with the policy's answer.
5. **Rows the policy cannot judge** (a block with too few clean bubbles: an Absent bubble, a two-option stream) are
   never "settled" (`PageDecider.settled`: a bubble compared with itself passed a filled Absent bubble as blank) and
   are read the ordinary way **with** their flags in both readings (before: without flags).
6. **Unclear-mark sensitivity back to 8** (default, built-in templates, drawer and test window; ADR-045 had 10).
   At 9 MBDL001 would flag 10 more sheets, every extra flag a clear single answer drawn as a loop, tick or partial
   fill.

## Validation

Old code (`backup-2026-11-04-before-bubble-fix`, `3a96791`) against new, the owner's templates (MBDL at sensitivity
8 with Light marks Sensitive and Paper_Type unflagged; EBSR `ebsr0021278-2`), bubbles and codes only:

| Batch | Intelligent answers changed | To review, intelligent (old → new) | To review, standard (old → new) | Standard answers changed (flagged) |
|---|---|---|---|---|
| MBDL001 (2,727) | 23: 2 Absent fills now read, 17 faint stream marks (flagged), 4 Paper_Type (unflagged by choice) | 20 → 114 | 642 → 1,619 | 228 (224) |
| EBSR002 (1,289) | 0 | 67 → 84 | 276 → 511 | 46 (46) |
| EBSR125 (447) | 0 | 55 → 67 | 135 → 264 | 32 (31; the other: handwriting spilling into a box, now blank, right) |
| RBSR018 (543) | 0 | 18 → 37 | 64 → 165 | 8 (8) |

- The owner's sheets: MBDL0010011 Q1, Q7, Q16 (the original faint second marks) flagged; MBDL0010012 Q6 and Q12
  flagged with Intelligence on; MBDL0010013's blank-question flags gone (Q18, Q20, light answers, stay);
  MBDL0010016 Q1, Q2, Q20, Q23 flagged.
- Every changed intelligent answer and samples of every other kind of change were looked at (contact sheets in
  the session's scratch folder, deleted afterwards).
- **Flag if strong** (the main CRATOR's default), the same templates set to it: MBDL001 642 → 633 sheets to review
  (Light mark flags 389 → 102: the disc reads those marks), 228 answers changed, all flagged but 4 Paper_Type
  columns (unflagged by the owner's choice) and 1 clearly filled Absent bubble now read; EBSR002 276 → 282, 46
  changed, all flagged. Looked at: the disc ignores a smudge or blot beside the circle, a crossed-out circle, a
  drawn ring, erasure ghosts and handwriting spilling into a box; loops drawn on the printed line, which only the
  box saw, are flagged (the guard of decision 1).
- **Speed**: one thread, the full sheet (straighten, bubbles, codes): 66.5 → 66.6 ms (no measurable change); the
  reader alone +0.8-1 ms per page. A whole batch with 12 processes x 2 threads, old and new alternated three
  times: MBDL001 14.14 → 14.74 s (+4%, 0.6 s for 2,727 sheets), EBSR002 5.27 → 5.49 s (+4%): the second
  threshold per question and the guard are Python work that two threads per process share.
- `tests/test_circle_reading.py` (14: the setting per template source, the disc means against the mask for six box
  sizes and four discs, a light-pencil sheet, a faint erasure, a doubtful second fill on a page and in the rules'
  choice, a filled Absent bubble, alike blank questions); the Decide, Intelligence, sheet-engine and Light marks
  suites updated where the change is intended; the full suite.
