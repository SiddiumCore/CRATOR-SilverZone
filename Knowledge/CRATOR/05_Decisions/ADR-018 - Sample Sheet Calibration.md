---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-03
tags: [crator, decision/adr, accuracy]
---

# ADR-018 — Calibration on sample sheets

- Status: accepted
- Date: 2026-10-03
- Platforms: shared

## Context

The owner asked for a testing step: work with ~5 sheets, recalibrate, then run
the whole batch. Different scanners/printers shift sheet content by a few
pixels relative to the corner markers; the symptom is marks flagged as unclear
on every sheet even though the template is correct.

## Decision

- The **Test on samples** dialog reads 1–12 sheets spread through the folder
  with the exact batch code path (`review.test_template_on_sheets`).
- **Calibrate** offers: nudge every field and zone by `(dx, dy)` in 2 px steps,
  **Auto-calibrate**, and the unclear-mark flag sensitivity
  (`review.lowConfidenceMargin`). Every change re-tests the same sheets.
- Auto-calibrate (`src/generic/calibrate.auto_calibrate`) draws a filled disc at
  every expected bubble and cross-correlates it (FFT, half resolution, sub-pixel
  peak) with the darkness of the full-resolution aligned pages — the matched
  filter for filled marks. The search radius stays below half the bubble pitch.
  Offsets under 2 px or improving clarity by less than 3% are reported as
  "already aligned" (marks are never perfectly centred).
- Saving applies the offset to `crator.fields[].origin`, `zones[].rect` and, for
  legacy templates, `fieldBlocks[].origin`. Built-ins are saved as a copy
  ("… (calibrated)"), which the Process screen then selects. "Process all" is
  disabled while an unsaved calibration is applied.

## Alternatives considered

- Maximising the engine's threshold margins: too insensitive (a 6 px shift
  changed the score by 3%) and slow (5–10 s).
- Ring masks on printed outlines / edge maps: printed letters and box lines
  bias the peak; at processing resolution the pink outlines are nearly
  invisible.

## Validation

- Silverzone built-in shifted by (0,0), (6,−4), (−9,7), (3,3), (−12,0), (5,0),
  (0,8): every case converges to the same point within 3 px of the original
  (0.6–1 s for five sheets); the unshifted template is reported aligned.
- Reading all 60 sample sheets at the calibrated position: 0 changed cells,
  0 issues (the opposite shift raised 60 unclear-mark flags).
- `tests/test_calibration.py`.

## Related code and notes

`src/generic/calibrate.py`, `agent/api.py` (`/api/templates/calibrate/auto`,
`/api/templates/{id}/calibrate`, `calibration` in `/api/templates/test`),
`web/src/components/TestDialog.tsx`.
