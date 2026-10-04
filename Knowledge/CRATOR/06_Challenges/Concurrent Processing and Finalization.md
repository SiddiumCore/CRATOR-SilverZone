---
type: challenge
status: resolved-pending-mac-rerun
platforms: [shared, windows, macos]
last_verified: 2026-10-04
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

## Runs from the app slower than the benchmark (4 October 2026)

- **Symptom:** the owner's batch of 1,289 EBSR scans took 21 s in the app
  (3,758/min) while the same command measured 14.5 s (5,300/min).
- **Investigation:** engine, Python environment, output folder, console window
  state and the agent's HTTP path all measured 14.5 s; only the owner's own agent
  (started with `python -m agent.run_server` in a Command Prompt) was slow.
  Sampling CPU per core during its run showed logical CPUs 16-27 (the 12
  efficiency cores) at 95 % and 0-15 (the 8 performance cores with
  hyper-threading) at 10-56 %.
- **Root cause:** Windows 11 classed the workers as background work and gave them
  EcoQoS, so Thread Director kept them on the efficiency cores. Nothing was set
  explicitly (`GetProcessInformation` showed no throttling flags); it is the
  scheduler's own background heuristic.
- **Fix:** every worker process opts out of execution-speed throttling at start
  (`src/utils/power.py`). Same agent, same batch, no restart: 14.6 s, 5,294/min,
  all 28 logical CPUs busy.
- **Evidence:** `tests/test_power.py`; measurement with `tools/bench_speed.py`
  and a per-core sampler (Test and Release Gates).

