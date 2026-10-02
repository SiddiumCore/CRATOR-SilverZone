---
type: challenge
status: resolved-pending-mac-rerun
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, challenge/concurrency]
---

# Concurrent processing and finalization

## Symptoms

- OMR waited for Gemini and became network-speed-bound.
- A fast worker could exit before output discovery, briefly publishing `done` too early.
- Stop could leave a finalizer or descendant alive.
- Duplicate clicks could prepare the same output twice.

## Solution

Launch OMR and Gemini independently, publish separate progress, and let one tracked watcher own terminal-state publication after merge/output discovery. Reserve a run atomically before outputs are prepared. Cancellation propagates through workers, contact merge, Access creation, and finalizer joins. Mac workers have independent process groups.

## Failure semantics

Individual Gemini failures are recorded and merged as blank contacts. They never cancel successful OMR output. Checkpoints reuse only unambiguously successful sheets and retry missing/corrupt/failed legacy records.

## Regression rule

Test rapid completion, duplicate start, partial failure, Stop/Quit, checkpoint resume, output discovery, and released port. Actual Mac process-group validation remains required after the shared merge.

