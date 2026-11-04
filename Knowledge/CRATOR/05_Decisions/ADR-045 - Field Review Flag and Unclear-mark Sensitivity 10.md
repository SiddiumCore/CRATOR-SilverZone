---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-04
tags: [crator, decision/adr, review, flags, drawer, reading-settings, ui]
---

# ADR-045: "Flag for review" on a bubble block; Unclear-mark sensitivity 10; plain words for both reading settings

- Status: built and tested in source on 4 November 2026 (owner's list of that day, items 21-23 of `Update_this.md`,
  to be ported to the main CRATOR).
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]] (Light marks and Unclear-mark
  sensitivity), [[Knowledge/CRATOR/05_Decisions/ADR-044 - Intelligence Switch|ADR-044]] (the SilverZone reading the
  numbers below come from)

## Context

After testing 2.3.1 on MBDL001 (2,727 sheets), the owner asked on 4 November 2026:

- Why the light second marks of one sheet (MBDL0010011, Q1, Q7, Q16; Intelligence off) were not flagged. They were
  8.0, 8.1 and 8.4 grey levels from the line between marked and blank, just outside Unclear-mark sensitivity 8.
  He chose: "make the unclear 10 as default".
- "Why do we even have the unclear mark sensitivity, its confusing, if we have the light marks control then why?"
  The two do different jobs (Light marks: what is read, only in questions that came out blank; Unclear-mark
  sensitivity: what is shown to a person, never changing an answer). Under Decide the sensitivity is still the only
  thing that flags an unclear roll number, code or paper type. He chose: "Keep it with more clear wording, its still
  confusing."
- "Is it possible to ignore some of the multiple marked values, like test paper types and all because the barcode
  also has this?" He chose a per-block switch ("Q3 a"). Grading is done by the ERP, never by CRATOR's Evaluate.

## Decision

1. **Per bubble block, "Flag unclear or double marks for review"** (`flagUnclear`, on by default, stored only when
   off; `fields.normalize_field`, `assemble.flags_marks`). Off: the block is read and written as before (`AB`, a
   combined code's `*B`), but `multi`, `low_conf`, `light_mark` and `centre_mark` are not raised for it; a required
   blank (`blank`), an empty column inside a number (`incomplete`) and the Expected format (`invalid`) still are, as
   for handwriting with "Flag unclear handwriting" off. With **Several marks allowed** on, the box reads "Flag unclear
   marks for review". Drawer only: designer blocks are compiled from the design and stay flagged.
2. **Unclear-mark sensitivity defaults to 10** (`DEFAULT_LOW_CONFIDENCE_MARGIN`, the drawer's and the Calibrate bar's
   defaults, the five built-in templates). `normalize_crator` stores the margin in every template it saves, so every
   template saved before keeps its own value (all six of the owner's hold 8.0): **Use defaults**, or 10 typed in, makes
   it 10. Templates were not changed by the update.
3. **Plain words**: Light marks: "How faint a mark can be and still count. It only fills in blank answers."
   Unclear-mark sensitivity (`UNCLEAR_MARK_HELP`, drawer and test window): "Asks you to check a mark that is almost on
   the line between filled and empty. It never changes an answer. Higher means more to check." With Second mark Decide
   (SilverZone) both add that they are used for roll numbers and other codes, and for the standard reading
   (Intelligence off). The Guide adds: "In short: Light marks is how faint a mark CRATOR can still see; Unclear-mark
   sensitivity is how quickly it asks you when it is not sure."

## Validation

- `tests/test_field_review_flag.py` (5), `tests/test_intelligence.py`, the web `ReadingSettings` tests, Guide check,
  `tsc`; full Python suite 11,459 passed (9 skipped, 2 expected failures), web tests 9 + 17.
- Headless Edge against a private agent (the repo's two sample sheets, a copy of olympiad-50): the block's box ticked by
  default, unticked and saved as `flagUnclear: false` on that block only; the drawer's new wording and default 10.
- MBDL001, recomputed from the run's stored reads on a scratch copy (no image read; margins, the per-position reads of
  the paper type, the stored barcode results; the reconstruction matched the stored issues on 2,726 of 2,727 sheets),
  sheets to review:

  | Unclear-mark sensitivity | Paper_Type flagged | Standard reading | Intelligent (SilverZone) |
  |---|---|---|---|
  | 8 | yes | 579 | 46 |
  | 8 | no | 564 | 20 |
  | 10 | yes | 706 | 68 |
  | 10 | no | 684 | 20 |

  With the paper type unflagged, the 20 left with Intelligence on are the sheets whose barcodes were not read. At 10
  the paper type alone would add 22 unclear marks to the intelligent review, so the two changes go together for MBDL.
- MBDL0010011 read again at sensitivity 10: Q1, Q7 and Q16 flagged in the standard reading; the intelligent reading
  stays OK.

## Consequences

- More flags in the standard reading (+22% on MBDL001 at 10); the main CRATOR, which flags every question this way,
  should measure on its own batches before taking item 22.
- A block with the box off can let a wrong paper type or code through unseen: use it only where another part of the
  sheet gives the same value (here the barcode). Grading in CRATOR with several answer-key sets picks the set from the
  paper type: `*B` or a blank there cannot pick one.

## Amendment (4 November 2026, evening): back to 8

Tested the same evening, 10 flagged the blank questions of lightly marked sheets (MBDL001: 318, against 19 at 8;
every one with bubbles at most 8.6 grey levels apart) and 474 more light but clear answers. The default, the
built-in templates and the screens are at 8 again (owner: "yes and yes"; his MBDL template set back to 8). What the
faint second marks of MBDL0010011 needed is
[[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046]]: the reading inside the
printed circle, the faint-mark flag of Decide's standard reading, and blank questions with alike bubbles never
unclear. Decision 2 above is superseded; decisions 1 and 3 stand.

## Related code and notes

`src/generic/fields.py`, `src/generic/assemble.py`, `src/generic/review.py`, `templates/library/*/template.json`,
`web/src/editor/Inspector.tsx`, `web/src/components/ReadingSettings.tsx`, `web/src/components/TestDialog.tsx`,
`web/src/api/platform.ts`; Guide 02-process, 03-results, 05-templates, 06-drawer, 12-troubleshooting, 13-reference;
`Update_this.md` items 21-23.
