---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-25
tags: [crator, decision/adr, speed, marker-alignment, engine]
---

# ADR-038: Each batch tries its own marker size first

- Status: built and validated in source on 25 October 2026 (inspection P1, the validation session the owner chose on
  24 October 2026 and confirmed with "1 A 2 A 3 A" on 25 October 2026). Committed and pushed on 25 October 2026
  as `8d6f476` (owner: "1. A 2. A"); not released.
- Date: 2026-10-25
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261025-02)

## Context

`MarkerCrop` (ADR-024) correlates eleven scaled copies of the corner marker in four corner regions and keeps the size
whose best corner scores highest. That search is most of the time per sheet: single thread, a median 82 to 88 ms of a
107 to 109 ms sheet on the owner's EBSR002 scans. A batch comes from one scanner and one design, so nearly every sheet
matches at the same size.

## Decision

- Before reading, the runner learns the batch's marker size from its first clear sheet in file order (at most three
  tries; a broken file is skipped): the full search, kept only when every corner clears the threshold by
  `MarkerCrop.HINT_MARGIN` (0.10). Worker processes receive it with their other arguments.
- For every sheet that size and its two neighbours are measured first. The size is kept only when it beats both
  neighbours (today's rule within the three) and every corner clears the threshold by 0.10. Otherwise the full search
  runs exactly as before, reusing the three sizes already measured.
- No hint is learned for a template without markers, or when none of the first three sheets is clear: then every
  sheet uses the full search, as before.
- The learning runs inside the timed part of the run, so the speed figure pays for it.

## Alternatives considered

- The previous sheet's size (the inspection's option a): 11 different decisions on 8,115 pages, and the result could
  depend on which thread read which sheet before. Rejected.
- Coarse to fine at half resolution: 60 different decisions. Rejected.
- The same hint without the margin: 4 different decisions, all on sheets without real markers. The margin removes them.

## Consequences and risks

- A sheet whose best size is far from the batch's (another scanner or design mixed in) does not beat its neighbours or
  clear the margin at the batch's size, and gets the full search.
- The decision can differ from the full search only when the batch's size beats its neighbours with all four corners
  clear while a size further away has a higher single corner. On 8,115 real pages and 972 bordered copies this never
  happened (0 different decisions, 0 different results). Not proven for every possible design; the frame check
  (ADR-035) still runs on every sheet.
- Reading one sheet on its own (Results re-read, Templates test, the handwriting reader's own straightening) uses the
  full search; on the validated corpus it gives the same frames.

## Invariants

- The hint comes only from the batch's own sheets, in file order: the same batch always reads the same way.
- The hint is used only when it clearly finds all four markers (margin 0.10). It can, in principle, accept a sheet
  the full search refuses (seen once on the corpus without the margin, never with it); such a sheet still passes
  through the frame check like every other.

## Validation

[[Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25|Reading validation of 25 October 2026]]: decision study
and end-to-end comparison, tests (fail on the old code), speed old against new.

## Related code and notes

- `src/engine/steps.py` (`MarkerCrop.size_hint`, `HINT_MARGIN`, `best_size(page, hint)`, `clear_size`),
  `src/engine/sheet.py` (`marker_size_hint`, `set_marker_size_hint`), `src/generic/runner.py`
  (`SheetProcessor.learn_marker_hint`, `marker_hint` argument, `GenericRun._run`).
- [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]],
  [[Knowledge/CRATOR/05_Decisions/ADR-035 - Wrong Marker Frames Refused or Flagged|ADR-035]].
