---
type: architecture
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-03
tags: [crator, architecture/concurrency]
---

# Process and concurrency model

- OMR and handwriting (Gemini and/or offline zones) run in separate, equal-priority processes. OMR must never block on Gemini network latency or on offline text recognition.
- The generic OMR process is itself a spawn pool of processes × threads (ADR-012). The handwriting process aligns each sheet once in threads and sends offline crops to its own spawn pool of PP-OCR reader processes (ADR-013); Stop kills the whole tree (Windows `taskkill /T`, Mac `killpg`).
- The agent spawns one extra process for grading (`agent/eval_worker.py`) so a big evaluation never slows the API.
- Their progress is independent. A tracked finalizer merges only after the required child work reaches a terminal state.
- Fast child exit must not expose `done` before output discovery and finalization complete.
- Stop/Quit cancels workers, merge/Access finalization, and watchers. On Mac, each worker has its own process group so descendants terminate together.
- Duplicate starts are rejected atomically before outputs are prepared.
- Gemini request concurrency is independent of OMR workers and remains bounded by its supported range.
- Runtime CPU budgeting reserves known JPG work and headroom for Gemini crop/alignment, offline handwriting readers (2–8 processes when used) plus the local agent/system, then offers the remaining safe OMR range. This is not CPU affinity and does not “block Windows cores.”
- Threaded OMR collection preserves deterministic input order.
- macOS diagnostic display levels 2–6 deliberately override OMR processing to
  one worker because OpenCV GUI windows are not thread-safe. Normal levels 0–1
  continue to use the requested clamped worker count; this exception does not
  serialize ordinary production OMR or Gemini.

Relevant decisions: [[Knowledge/CRATOR/05_Decisions/ADR-003 - Independent OMR and Gemini Processes|ADR-003]] and [[Knowledge/CRATOR/05_Decisions/ADR-004 - Runtime CPU Budget|ADR-004]].
