---
type: architecture
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-04
tags: [crator, architecture/system]
---

# System architecture

```text
Browser / GitHub Pages UI (React, hash routes; Guide = lazy chunk, F1)
          |
          | HTTP on loopback
          v
FastAPI agent — 127.0.0.1:5757
  agent/app.py   sessions, updater, Gemini settings, JPG/file tools
  agent/api*.py  generic routers: templates, runs/review, handwriting,
                 drawer, evaluation, designer/print, background jobs
  |            |                 |                  |
  |            |                 |                  +-- grading child process
  |            |                 |                      (agent/eval_worker.py)
  |            |                 +-- handwriting process (main.py --handwritingOnly)
  |            |                     Gemini requests + offline PP-OCR reader pool
  |            +-- OMR worker: spawn pool of processes x threads (src/generic/runner.py)
  +-- updater / platform services (pickers, open, credentials)
                   |
                   v
   <output>/.crator run record  ->  CSV + XLSX (+ Access) + evaluation files
```

The React UI and FastAPI contract are shared. The agent validates paths, reserves jobs atomically, launches workers, tracks independent progress, finalizes outputs, serves UI assets, and shuts down descendants.

- **Workers.** The OMR worker (`CRATORRunner` / `.app --crator-worker`) is
  itself a spawn pool of processes × threads
  ([[Knowledge/CRATOR/05_Decisions/ADR-012 - Hybrid Process and Thread Runner|ADR-012]]).
  The handwriting process sends Gemini zones to the API and offline zones to its
  own pool of PP-OCR reader processes
  ([[Knowledge/CRATOR/05_Decisions/ADR-013 - Zone Codes and ICR|ADR-013]]).
  Grading runs in one spawned child process so a large evaluation never slows
  the API ([[Knowledge/CRATOR/05_Decisions/ADR-016 - Post Run Evaluation|ADR-016]]).
  Stop and job cancel end whole process trees
  ([[Knowledge/CRATOR/03_Architecture/Process and Concurrency Model|Process and Concurrency Model]]).
- **Run record.** Every generic run writes `<output>/.crator/` (summary,
  per-sheet records, template snapshot, handwriting rows and checkpoint,
  reviewer edits and audit, evaluation record); review, exports, grading and
  post-run handwriting all read it through `runstore.load_run`
  ([[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014]]).
- **Guide.** The in-app user guide is bundled Markdown with screenshots, loaded
  only when opened ([[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]]).

Windows packages a launcher and a separate runner. macOS packages one `.app`; frozen workers re-enter its signed executable with `--crator-worker`. Platform adapters own native pickers, writable resources, credentials, Access export, process control, and updater behavior.

Shared code should contain behavior; platform guards should be narrow. See [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]], [[Knowledge/CRATOR/03_Architecture/Platform Integration|Platform Integration]] and [[Knowledge/CRATOR/07_Reference/Source Map|Source Map]].
