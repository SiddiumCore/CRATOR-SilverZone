---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, decision/adr, concurrency]
---

# ADR-003 — Independent OMR and Gemini processes

Network-bound Gemini work must not slow CPU-bound OMR. They run as separate equal-priority processes with independent progress and a tracked finalizer. Successful OMR always produces outputs; sheet-level Gemini failures become blank contact fields. Stop/Quit must cancel workers and finalization without publishing premature `done` state.


## Amendment (7 October 2026): the bubble reading hands over how it straightened each sheet

Measured: the handwriting process straightened every sheet a second time
(84 ms a sheet, as much CPU as the bubble reading), so an AI reading at 268
requests at once slowed the bubble reading by 46% (1,200 sheets, 24 workers).

- The processes stay separate. In a run with handwriting the bubble workers
  also write each sheet's page -> scan matrix (238 bytes of JSON, full
  precision) or a `.fail` marker into `<stage>/boxes` (`--hwStage`), and the
  run writes `.done` however it ends; the handwriting process (`--hwCropsFrom`)
  only opens the scan and cuts its boxes. Same pictures and values as before.
- Never a dependency: a sheet without a matrix (no markers, a stopped or
  crashed bubble run: the reader waits 120 s for the first and 30 s without a
  new one) is straightened by the handwriting process as before.
- Result: with the AI reading at 8 / 50 / 268 at once the bubble reading is
  1.6% / 3% / 9% slower (was 3% / 19% / 46%); handing over alone costs about 1%.
- Not handed over: the cut boxes themselves (compressing them cost the workers
  4-19 ms a sheet; raw files would take hundreds of MB for big batches).
