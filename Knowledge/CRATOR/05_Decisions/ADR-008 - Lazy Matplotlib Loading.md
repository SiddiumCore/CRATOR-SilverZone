---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, decision/adr, performance]
---

# ADR-008 — Lazy Matplotlib loading

Normal OMR import/startup must not initialize Matplotlib or build its font cache. `src/core.py` obtains pyplot only at level-6 diagnostic plotting sites; `src/utils/image.py` has no unnecessary eager plotting import. Diagnostic output retains the original `(10, 8)` figure size. `src/tests/test_matplotlib_lazy_import.py` guards both properties.

Packaged Apple-silicon validation found zero font lists after normal startup and
OMR. A fresh level-6 run built the cache once and the next run reused it
unchanged. macOS diagnostic display levels 2–6 use one OMR worker to keep OpenCV
GUI calls on one processing thread; this does not change ordinary levels 0–1.
