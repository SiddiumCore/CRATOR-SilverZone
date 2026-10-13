---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-13
tags: [crator, decision/adr, accuracy, omr, ui]
---

# ADR-030 — Second mark setting and "How marks are read" on the Process screen

- Status: accepted
- Date: 2026-10-13
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261013-03)
- Source: `8e7ff4e` (source), `627027b` (UI build), merged into master as `a769ba7`.
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]],
  [[Knowledge/CRATOR/05_Decisions/ADR-027 - Ink Inside the Printed Ring|ADR-027]]

## Context

The owner asked (11–12 October 2026): "is there a setting that if one bubble is fully filled in a question and the
other is not and just light or partial or a dot ...", "I want that CRATOR detects even the smallest dots, if I prefer
in this setting", and "I want the user to have the option to select, with visual information, how CRATOR will behave:
if I want CRATOR to take the most filled and not take the other, I can select that ... on the Process tab, below the
tip, the two settings, the sensitivity and the behaviour, with images". Then: "I just don't want false positives" and
"I want no complaints when I send it to customers".

Before this, a lighter mark beside a filled bubble was handled only by the darkness look: a second mark about half as
dark as the fill or darker was read (Multiple marks), fainter ones were ignored, and Light marks (ADR-019) ran only on
blank questions.

## Decision

A **Second mark** setting sits beside Light marks in a new **How marks are read** section on the Process screen (also
in the template test dialog and the drawer), saved with the template (`review.secondMark`). Each choice shows six real
example crops from a test scan with the outcome marked on each.

- **Flag if strong** (default): exactly the previous behaviour. A second mark dark enough to be an answer (for example
  a half fill or a badly erased answer) is read and the question flagged; dots, ticks and faint strokes beside a fill
  are ignored.
- **Ignore it** (the owner's "take the most filled and not take the other"): a row the default reads as one mark reads
  exactly as the default, with the same flags, even when a generous fill spills beyond the ring or has a pen tail.
  With two or more marks it keeps the darker one only when the other is clearly weaker inside the ring (an erased
  smudge, a lighter fill, a partial stroke, or a small cancel scribble inside the circle). Two solid fills, or a solid
  fill with crossing strokes (an X or asterisk running outside the ring), keep the default's result: both read and the
  question flagged. An X over an empty bubble counts as a cancelled option.
- **Always flag**: flags lighter second marks that stand out from the column's own printed bubbles (dots, ticks,
  scribbles, erased answers), compared option by option with the same option in clean rows of the block, so bold
  letters printed inside bubbles are not taken for marks. The description says plainly that very small marks or marks
  over printed letters can be missed.

## What was tried and rejected

- **A fourth Light marks level, "Every dot"** (smallest dots, also on the printed outline). Codex measured 72
  unregistered and 90 registered designs (per-option printed patterns from the nearest rows, subtraction, protection of
  printed pixels, dilation, registration to +-1 px in half-pixel steps). Designs with zero extra blank reads beyond
  Very sensitive in every harsh synthetic cell did not read any new dot reliably; designs that did read more also read
  empty bubbles (up to 1,107 extra blank reads). Very sensitive already reads pen dots of 8% of the bubble's diameter
  and pencil dots of 10% (strength 0.6) 16 of 16 in every ring, box and scan condition; dots exactly on the printed
  outline cannot be told from the print safely. Not shipped; the Light marks picker keeps three levels.
- **Always flag by re-reading the question without the filled bubble** (first implementation). On sheets with bold
  letters printed inside the bubbles (OMRChecker samples) the darkness look recomputed its jump from the remaining
  options and marked the bubbles with the inkier letters (B and D): "E" became "BDE". Replaced by the column
  comparison above.
- **Ignore it as plain "darkest wins"** (rounds 1–3). Students cancel an answer by crossing it out; the crossed-out
  bubble is the darkest, and 7 of 12 sampled resolutions on the owner's sheets took the cancelled answer.
- **Ignore it with a stand-alone crossing detector** (rounds 4–7). Round 4 added about 10 flags per sheet (12,298 on
  1,289 sheets). Round 5 flagged 302 clean single fills (about 100 sheets) because generous fills spill past the ring
  and looked "crossed". Round 6 fixed single marks but kept 2 crossed-out fills; round 7 kept 7 of 14, because
  off-centre crosses on real scans escaped the detector although 4,860 synthetic crosses were caught. Round 8 added the
  overriding rule that two solid fills are never resolved, independent of the detector.

## Consequences and risks

- The default is unchanged, so existing templates and results read exactly as before.
- Ignore it never adds work: on the owner's sheets it resolved 7 double marks (all correct) and added 1 flag. It can
  still pick wrongly when a cancelled answer is a lighter fill than the real one (indistinguishable by ink alone); such
  rows are rare and the teacher can choose Flag if strong.
- Always flag adds review work by design (on the owner's sheets 110 more sheets to review at Standard, 310 at Very
  sensitive). Very small dots and marks over printed letters can be missed, as the description says.
- Real-scan behaviour differed from synthetic fixtures twice (rounds 5 and 7); every reading change is therefore
  checked on real sheets of several designs before release
  ([[Knowledge/CRATOR/06_Challenges/OMR Detection Challenges|OMR Detection Challenges]]).

## Validation (13 October 2026)

- Owner's 1,289 EBSR scans, counts only (crops viewed privately and deleted):
  - Flag if strong: identical to the committed master at Standard, Sensitive and Very sensitive (0 answers or flags
    changed).
  - Ignore it vs default: 7 double marks resolved, all checked correct (erased smudge, lighter fill, partial stroke,
    cancel scribble, X over an empty bubble); every crossed-out solid fill flagged; 1 flag added.
  - Always flag vs default: 218 extra marks at Standard and 722 at Very sensitive (round 3 found 227 / 772); a random
    sample of 24 of the marks new in round 6 were all real faint fills, erasures or scribbles.
- Synthetic: 8,100 of 8,100 crosses flagged, 42 of 42 weak patterns resolved, 0 of 150 overflow false crossings, the
  six example crops stable, default and Always identical across 1,152 synthetic scans; 8,569 sensitivity tests and the
  full suite (9,542 passed) on the branch.
- Browser: the Process screen shows the setting with its examples and plain descriptions (headless Edge, 13 October).

## Related code and notes

`src/engine/marks.py`, `src/engine/settings.py`, `src/generic/fields.py`, `src/generic/runner.py`,
`src/generic/assemble.py`, `src/generic/calibrate.py`, `src/generic/library.py`, `src/generic/review.py`,
`agent/api.py`, `src/tools/make_second_mark_examples.py`, `tests/test_second_mark.py`,
`tests/test_second_mark_crossings.py`, `web/src/components/SecondMark.tsx`, `web/src/pages/ProcessPage.tsx`,
`web/src/editor/Inspector.tsx`; guide sections `process-reading`, `drawer-second-mark`. Codex's round reports are kept
outside the repository in `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\codex_reports\second_mark_rounds_5_to_8`.
