---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-07
tags: [crator, decision/adr, performance]
---

# ADR-008 — Lazy Matplotlib loading

Normal OMR import/startup must not initialize Matplotlib or build its font cache. `src/core.py` obtains pyplot only at level-6 diagnostic plotting sites; `src/utils/image.py` has no unnecessary eager plotting import. Diagnostic output retains the original `(10, 8)` figure size. `src/tests/test_matplotlib_lazy_import.py` guards both properties.

Packaged Apple-silicon validation found zero font lists after normal startup and
OMR. A fresh level-6 run built the cache once and the next run reused it
unchanged. macOS diagnostic display levels 2–6 use one OMR worker to keep OpenCV
GUI calls on one processing thread; this does not change ordinary levels 0–1.

## Amendment (7 October 2026): the engine no longer uses Matplotlib

CRATOR's own sheet engine ([[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]])
has no level-6 diagnostic plots, so reading sheets never imports Matplotlib at
all. Only the evaluation PDF charts use it (`src/scoring/report_pdf.py`,
imported lazily through the Agg canvas). The guard is now
`tests/test_matplotlib_lazy_import.py`: importing `src.engine`,
`src.generic.runner` and `main` loads no `matplotlib` module.
