---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-08
tags: [crator, decision/adr, handwriting, ai, offline, cost, format-check]
---

# ADR-050: Blank boxes are no longer "unclear" for a scanner streak or a box's side; a long dash means "none"; what AI costs a sheet, old way against new; a sheet sent to AI gets all its values from AI

- Status: decisions 1-3 built and tested in source on 8 November 2026 (owner's questions of that evening). Decision 4
  decided by the owner the same night ("get all its values from AI") and built. To be ported to the main CRATOR
  (`Update_this.md` items 29 and 30).
- Builds on [[Knowledge/CRATOR/05_Decisions/ADR-049 - E-mail and Mobile Check, Value Boxes, Whole List|ADR-049]]
  (contact box read offline first) and the empty-box rule of 1 November 2026 (`Update_this.md` item 18).

## Context

The owner read MBDL001 (2,727 sheets) offline with the contact box of ADR-049 and asked: (1) "Some of the fields are
empty and still getting uncertain"; (2) the offline reader is "just confused on just one or two fields, still will we
send it all to the AI?"; (3) "the AI notes the name and the number correct, and the email is empty, still we get
unclear handwriting on the email"; (4) the offline reader is sometimes right and still unsure ("accuracy comes first");
(5) "When we did this the previous way, was it more economically viable? like sending only the doubt ones?". He asked
for a test of 1,000 sheets "locally and then with ai in the new way and then the old way, in terms of money and
accuracy", and the price of one sheet sent to AI.

His run: 2,458 of 2,726 sheets had a flagged handwriting value (would go to AI). 749 blank e-mail boxes and 328 blank
WhatsApp boxes were flagged; the offline reader was unsure of 1,674 of 2,564 parents' names.

## Findings

1. **Why blank boxes were "unclear"**: the empty-box test of 1 November (ink inside the printed box, at a finer
   threshold so that faint pencil counts, at most 20 page px, no speck over 10) failed on faint **scanner streaks**:
   1-2 px wide, about 13 grey levels darker than the paper, broken by the threshold into pieces of 13-25 px inside the
   box, at the same place on most sheets. 212 blank WhatsApp boxes were "crossed out": the zone holds its printed box's
   right side only, and the strike test, measured on the ink's bounding box (2 px wide), took the side for a line
   across 100% of it.
2. **What a request costs** (`gemini-3.1-flash-lite`, Google's list price of 8 November 2026: $0.25 per million input
   tokens, $1.50 per million output tokens, thinking included; ₹93.98 to the dollar): one picture is about 1,092
   tokens whatever its size (Gemini 3 default image resolution), the instructions 300-435, the answer 40-65; no
   thinking tokens. A sheet sent: about $0.00043-0.00048, **₹0.040-0.045**. One request per sheet in both the old and
   the new way (flagged boxes are joined into one picture), so the cost follows the number of sheets sent, not the
   number of values asked.
3. **1,000 MBDL001 sheets** (random, the app's own code: offline batch on a private agent, then the real AI pass;
   2,810 requests, 0 failed; the new offline reading equal to the owner's run on all 1,000 sheets). Every value on
   which the ways disagreed (323) was judged by eye; elsewhere the value all three AI readings agree on is taken as
   right. 4,000 contact values:

   | Way | Sheets to AI | Cost | Right | Wrong, not flagged | Flagged for the team | Not judged |
   |---|---|---|---|---|---|---|
   | Offline only, old (four boxes) | 0 | 0 | 2,292 | 57 | 1,569 | 82 |
   | Offline only, new (contact box, kinds, check) | 0 | 0 | 2,278 | 29 | 1,611 | 82 |
   | Old + AI for unsure | 897 | ₹35.5 | 3,746 | **145** | 27 | 82 |
   | New + AI for unsure (ADR-049) | 913 | ₹36.6 | 3,764 | **56** | 98 | 82 |
   | New, AI asked all four values of each sheet sent | 913 | ~₹41 | 3,774 | **36** | 108 | 82 |
   | AI for every sheet | 1,000 | ₹45.1 | 3,774 | **35** | 109 | 82 |
   | **Built (decision 4), its own real run** | 913 | ₹41.8 | 3,775 | **41** | 103 | 81 |

   The row "AI asked all four values" is worked out from the readings of "AI for every sheet"; the built pass, run for
   real on the same 1,000 sheets (913 requests, 0 failed), gave 41: AI does not answer exactly alike twice (five
   answers were new and judged by eye: one right, three wrong, one undecidable).

   The old way's silent errors were mostly mobiles with a digit missing or added (42), addresses cut at the box's edge
   or with the "@" or ".com" misread (42) and names (42); the check of ADR-049 sends those to AI or to the team.
   "Unsure only" never asks AI about a value the offline reader is sure of: 29 of the 56 silent errors are such values
   (14 parents' names: a last letter dropped, a vowel misread, a surname cut at the box's edge; 8 WhatsApp names, 4
   addresses, 3 mobiles); the other 27 are AI's own misreads. Of the values the offline reader was sure of, AI read 27
   right that the offline reader had wrong, and 8 wrong that it had right (6 of them a digit of a mobile number).
4. **The offline reader on MBDL001** is unsure of most children's writing (65% of parents' names), so offline first
   sends about 90% of this batch's sheets anyway: it saves about 20% against AI for every sheet (₹36.6 against ₹45.1 per
   1,000). On neater batches it saves more.
5. **Long dash**: AI answers a line drawn for "none" with "—" (U+2014); the e-mail check took it for an address
   ("Not an e-mail address: —", 3 boxes in 1,000 sheets), and result files got "—" from AI and "-" offline.
6. **What "wrong, not flagged" means** (owner's question after the report): nothing detects these values. Both
   readers were sure (or the offline reader was sure and the sheet never went to AI), and the value is in its form
   (ten digits, a whole e-mail address), so no flag sends it to the team: it goes into the result files as final. In
   the built pass's real run, 39 of the 41 are AI's own misreads on sheets sent (a letter or a digit: a letter of a name
   doubled or misread, one digit of a mobile number, a surname left out of an e-mail address), 2 are values the offline
   reader was sure of on sheets never sent. A check that flags a value when the offline reader was sure and AI reads
   it differently would catch 9 of them (in 7 the offline reading was right) and add 39 flags per 1,000 sheets, 23 of
   them on values AI read right; the other 30 are values both readers had trouble with, which no comparison catches.
   Not built: it is the owner's choice between more work for the team and fewer silent errors.
7. **Whole volume** (owner: 15,00,000 sheets): a sheet sent costs ₹0.0458 in the built pass (1,535 input and 69
   output tokens on average). On the owner's batches 85% (MBDL001 after decision 1) to 99% (EBSR002, EBSR125,
   RBSR018, read offline) of the sheets have an unsure value; 15 lakh sheets: about ₹58,000 at 85%, ₹68,700 if every
   sheet goes (about $620-730). Google's Batch API is half the price but answers within up to a day; CRATOR does not
   use it. The built pass read 913 sheets in 123 seconds (16 at once).
8. Also seen, not changed: the strike test flags printed capitals with a bar across their width (E, F, L) and dense
   bold printed names as "crossed out" (Section 184, Participant name 173 of 2,726 on MBDL001; 42 sheets go to AI for
   that alone, about ₹1.7 a batch). The test was tuned on the owner's 43-batch set; measuring it on the writing only
   (a box's sides left out) brought 25 false "crossed out" flags back on blank boxes, so it was not changed.

## Decision

1. **Scanner streaks** (`handwriting_local.box_interior_ink`): a thin upright piece of ink inside the printed box (at
   most 2 page px wide, at least 3 times as tall) is left out when its column is also at least 4 grey levels darker
   than the paper beside it above and below the box: a streak runs down the page, a written "1" stands on clean paper
   and still counts (the rule of 1 November that a single short stroke keeps the flag holds).
2. **A box's side alone** (`crossed_out`, `_only_box_sides`) is never "crossed out". With anything written in the box
   the strike and density tests decide as before.
3. **Dashes** (`value_checks.DASHES`, `says_none`, `as_dash`): long and short dashes count as "none"; an AI answer
   made only of dashes is written "-", as the offline reader writes it.
4. **A sheet sent to AI gets all its values from AI** (owner, 8 November 2026: "get all its values from AI";
   `handwriting_plan.asked_columns`, `handwriting._run_ai_unsure_extraction`): a sheet with an unsure value is sent as
   before, and AI is asked every value of its handwriting boxes set to AI, the sure ones too; boxes set to Offline and
   boxed-character fields send only their unsure values, and a value corrected on Results is never asked. AI's
   readings are kept, with its own doubt and the e-mail and mobile check flagging as before. Where AI reads nothing in
   a value the offline reader was sure of, the offline reading stays and is flagged when it holds more than a mark (the
   readers disagree: never silently); a blank or a dash both readers see as none stays as it was, unflagged. Measured:
   56 to about 40 silent errors per 1,000 sheets for ₹4.6-5.2 more (₹36.6 to ₹41.8; ₹45.1 for AI on every sheet).

## Validation (real data only in the session scratchpad)

- Every box of four batches read with the old and the new code. MBDL001 (2,726 sheets x 9 boxes; the old code's
  readings equal the owner's run on all 24,534): no text changed; 684 flags cleared (e-mail 441, WhatsApp 230, parent's
  name 13), every one looked at by eye with the contrast stretched three times: none holds writing (streaks, dust,
  writing showing through from the back of the page, the tail of a letter from the line above); 72 lose "crossed out"
  and stay "unclear". EBSR002 (both of its templates), EBSR125, RBSR018: 10,890 boxes, one change (a blank box
  "crossed out" now only "unclear").
- On the 1,000 sheets: 258 flags cleared, 63 fewer sheets sent (913 to 850, ₹2.5 less per 1,000), and AI's answer for
  each cleared box was blank too (no value changed).
- Decision 4, its own real run on the same 1,000 sheets (913 requests, ₹41.78, 123 s, 0 failed): 3,775 right, 41 wrong
  and not flagged, 103 flagged, 81 not judged; AI changed 43 values the offline reader was sure of: 23 to the right
  value, 9 to a wrong one (7 of them right offline), 4 flagged, 7 undecidable from the picture. Every new reading not
  seen in the earlier runs (5) was judged by eye.
- Tests: `tests/test_handwriting_empty_box.py` (a streak through an empty box is blank; a stroke beside a streak, and a
  faint stroke only inside the box, keep the flag; a box's side alone is not crossed out; dust beside a side is unclear
  but not crossed out; writing beside a side goes to the strike test as before), `tests/test_value_checks.py` (dashes as
  "none", `as_dash`, an AI answer of dashes; which values a sent sheet is asked, `asked_columns`; every value of the
  contact box asked and kept; no answer: sure values with writing flagged, blank ones not; AI unsure of a sure value
  flagged; a dash AI leaves blank stays).

## Consequences

- Fewer false "unclear" flags on blank boxes drawn taller than their printed box: fewer sheets sent to AI, fewer
  values in Handwriting To Check after an offline-only batch.
- The price of AI is set by the number of sheets sent; the picture is about 70% of it. Lower image resolution
  (`media_resolution`) would cut it but was not tested: handwriting needs the detail, and the whole batch costs about
  ₹100.
- A sheet sent costs about 14% more than when only its unsure values were asked; on MBDL001 the result files
  carry about 15 fewer silent errors per 1,000 sheets, and AI changes values the offline reader was sure of (right
  23 times, wrong 9 times, in 1,000 sheets).
- Open: a disagreement flag (finding 6, the owner's choice); the strike test on printed values (finding 8).

## Related

`src/generic/handwriting_local.py` (`STREAK_WIDTH`, `STREAK_DARKER`, `_streak_piece`, `box_interior_ink`,
`_only_box_sides`, `crossed_out`), `src/generic/value_checks.py` (`DASHES`, `as_dash`), `src/generic/handwriting.py`
(`GeminiZoneExtractor.parse`, `_run_ai_unsure_extraction`), `src/generic/handwriting_plan.py` (`asked_columns`),
`web/src/pages/ResultsPage.tsx` (the paid-request confirmation); Guide: Settings (What is sent, and what it costs),
drawer (handwriting zone tip, value boxes), Process (Send unsure sheets to AI), Results (Read only unsure handwriting
with AI).
