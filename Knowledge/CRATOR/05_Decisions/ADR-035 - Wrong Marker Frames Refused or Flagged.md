---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-17
tags: [crator, decision/adr, accuracy, omr, alignment]
---

# ADR-035 — A sheet lined up by wrong corner marks is refused, or flagged when unsure

- Status: accepted (owner, 17 October 2026: "refuse doubtful sheets, with the cut-off measured so that no correct
  sheet on any batch is refused"; reading speed may drop by at most 2%)
- Date: 2026-10-17
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261017-06)
- Source: `macos/FINDINGS.md` F24; measured by Codex (F24, F24b, F24c), rule chosen by Claude, built by Codex to
  Claude's brief, reviewed and re-run by Claude (`ea7a549`)

## Context

A marker template straightens each scan by the four corner marks it finds. Sometimes the four "marks" are not the
sheet's own (a dark square, a fold, a sheet of another design): the page is warped wrongly, every answer is read from
the wrong place, and the sheet was accepted with a normal status. The owner's batches had 32 such sheets
(RBSR018 8, EBJR002 20, Mix 4, after review of every candidate).

Two signals were measured. The frame's geometry separates every correct flatbed scan (at most 0.81° off square)
from every real wrong frame (at least 4.92°), but a correct phone photo is 11.5° off square, so geometry alone
would refuse genuine photos. A page check (how much of the template picture's print the straightened page has
within 1 px) separates the frames that pass the gate on this corpus only by where the gate sits: correct frames
with shadow, blur and JPEG 60 score as low as 0.447 even when straight, and real wrong frames as high as 0.541.
No single page cut-off refuses every wrong frame without risking a correct one.

## Decision

Two stages and two outcomes, after the existing marker-crop validity check (`src/generic/frame_check.py`):

- **Geometry gate** on every marker-straightened sheet: the four centres mapped back to the scan's pixels (the
  processing resize can stretch x and y differently). Usual when the worst corner is within **5°** of square and
  opposite edges within **|log ratio| 0.08**. Usual sheets are read exactly as before; nothing else runs.
- **Page check** only for an unusual frame, against the template's `reference.jpg` (384 × 384, printed ink within
  1 px): below **0.38** the sheet is **refused** (Error, *Alignment markers not found: the marks found in the corners
  do not line up the sheet with its template*, no answers); from 0.38 to below **0.59** it is read as before and
  flagged `frame_check` (**Alignment unsure**); from 0.59 it is accepted.
- Without a usable picture (none, unreadable, or under 200 ink pixels) an unusual frame is flagged, never refused.
- 0.38 sits 0.067 below the lowest correct frame measured at any angle and in the empty gap of the real wrong
  frames (0.360 to 0.406); 0.59 lies between the highest real wrong frame past the gate (0.541) and the lowest
  correct one (0.640).
- The picture is read only for the first unusual sheet, once per reader (one per worker process) and shared by its
  threads. It is kept on the reader, not the process, because the agent tests templates in-process.

## Evidence

- HEAD against the new code through `main.py --generic`, sheet by sheet: 2,995 sheets in 42 groups (the owner's
  EBSR002, EBSR125, RBSR018, EBJR002 and Mix batches, every repository design, both Guide sets twice, harsh
  synthetic controls with 1.44x and ±3 px boxes, the phone photo). Identical except exactly the 23 expected
  refusals, the 8 expected flags (answers kept) and the phone photo's no-picture flag.
- Every F24b/F24c measurement: 0 of 2,774 real and 0 of 1,293 synthetic correct frames refused (36,936 F24c
  attempts: 6–15% projective tilt, ±5/10° rotation, shadow, JPEG 60, blur, heavy marks, missing and replaced marks);
  wrong frames 2,442 refused and 447 flagged.
- Parity with the measurement: 2,822 natural geometries (largest difference 1.8e-14°), 2,807 scores (exact), 500
  regenerated synthetic rows.
- Speed: one thread, +0.07 to +0.16 ms per sheet, 0.10% to 0.25% of a sheet's whole reading on the four batches;
  one page check 1.6 to 2.0 ms. Throughput old against new on the idle PC: [[Current_Progress]].

## Consequences

- 23 of the owner's wrong frames now show as Errors and 8 as **Alignment unsure** (answers kept for checking); one
  real wrong frame (EBJR0020318, 4.92° off square) still passes as a usual frame.
- A phone photo of a template without a picture is flagged for checking, not refused; templates made in the Drawer
  or Designer always have the picture.
- Wrong frames that look square (for example a different layout whose marks are in the same places) are outside
  this check by design.
- Added 23 December 2026: such a sheet is no longer read as if it were right. [[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]
  compares its print at the template's bubbles and gives it the flag of this ADR (`frame_check`). The frame rule and its
  thresholds are unchanged.
- `tests/test_frame_check.py` holds the rule; the thresholds are evidence, not tuning knobs: change them only with a
  new measurement on every design.
