---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-03
tags: [crator, decision/adr, performance, concurrency]
---

# ADR-012 — Hybrid process × thread runner

- Status: accepted (refines [[Knowledge/CRATOR/05_Decisions/ADR-004 - Runtime CPU Budget|ADR-004]])
- Date: 2026-10-03
- Platforms: shared

## Context

The legacy runner used one process with N threads. Profiling on a 28-thread
Windows machine showed ~2,000 sheets/min at 16 threads, capped by the GIL and a
page-wide pyzbar decode serialised behind a lock (26 ms/sheet), plus marker
cropping (63 ms) and Hough validation (12 ms). The owner rule is that no change
may reduce speed or accuracy (the Mac reference is 1,800 sheets/min at 100%).

## Decision

- `src/generic/runner.py` runs `SheetProcessor` (one `Template` per thread) in a
  **pool of spawned processes, each with a few threads**:
  `plan_parallelism(workers, total)` → `processes = min(12, max(2, workers // 2))`,
  `threads = workers // processes`, used when `workers >= 4` and the batch has
  at least `MIN_SHEETS_FOR_PROCESSES` (48) sheets; smaller jobs use threads only.
  `CRATOR_RUNNER_PROCESSES` overrides (0/1 = threads only).
- Spawn context everywhere; `main.py` calls `multiprocessing.freeze_support()`
  so frozen workers start; any pool failure falls back to threads.
- Page-wide barcode decoding is removed: codes are read from **zones** cut from
  the original scan (see [[Knowledge/CRATOR/05_Decisions/ADR-013 - Zone Codes and ICR|ADR-013]]).
- Bubble reading itself (marker search, thresholds) is unchanged — no
  approximation was introduced for speed.
- Progress is throttled to one event per 0.2 s; the run ends with a
  `CRATOR_SUMMARY` line and `run.json` records workers and sheets/min.

## Measurements (Windows, 28 logical processors)

| Mode | Sheets/min |
|---|---|
| Legacy, 16 threads | ~2,000 |
| Generic, threads only | 3,459 |
| Generic, 6×3 or 8×2 processes, 1,200 sheets | ~5,080 |
| Generic, 400 sheets incl. pool start-up | 4,425 |

A/B against the legacy output: 0 mismatches over 24,800 cells.

## Consequences and risks

- Each process loads its own template/engine (~100 MB RSS each).
- Stopping a run must kill the whole tree: Windows uses `taskkill /T /F`; macOS
  uses `killpg` on the worker's process group (verify on Mac — see [[mac_updates]]).

## Invariants

- Results are identical regardless of process/thread split (records are sorted
  by input order before writing).
- A worker crash for one sheet yields an `error` record for that sheet, never a
  silent drop.

## Validation

`tests/test_generic_api.py::test_full_run_review_edit_export`; A/B script in the
session scratchpad (`ab_runner.py`); benchmark set of 400/1,200 Silverzone scans.

## Related code and notes

`src/generic/runner.py`, `main.py`, `agent/app.py` (`start_run`),
[[Knowledge/CRATOR/03_Architecture/Process and Concurrency Model|Process and Concurrency Model]].
