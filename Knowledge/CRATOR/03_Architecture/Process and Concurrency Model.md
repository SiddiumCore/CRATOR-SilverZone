---
type: architecture
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, architecture/concurrency]
---

# Process and concurrency model

- OMR and Gemini run in separate, equal-priority processes. OMR must never block on Gemini network latency.
- Their progress is independent. A tracked finalizer merges only after the required child work reaches a terminal state.
- Fast child exit must not expose `done` before output discovery and finalization complete.
- Stop/Quit cancels workers, merge/Access finalization, and watchers. On Mac, each worker has its own process group so descendants terminate together.
- Duplicate starts are rejected atomically before outputs are prepared.
- Gemini request concurrency is independent of OMR workers and remains bounded by its supported range.
- Runtime CPU budgeting reserves known JPG work and headroom for Gemini crop/alignment plus the local agent/system, then offers the remaining safe OMR range. This is not CPU affinity and does not “block Windows cores.”
- Threaded OMR collection preserves deterministic input order.
- macOS diagnostic display levels 2–6 deliberately override OMR processing to
  one worker because OpenCV GUI windows are not thread-safe. Normal levels 0–1
  continue to use the requested clamped worker count; this exception does not
  serialize ordinary production OMR or Gemini.

Relevant decisions: [[Knowledge/CRATOR/05_Decisions/ADR-003 - Independent OMR and Gemini Processes|ADR-003]] and [[Knowledge/CRATOR/05_Decisions/ADR-004 - Runtime CPU Budget|ADR-004]].
