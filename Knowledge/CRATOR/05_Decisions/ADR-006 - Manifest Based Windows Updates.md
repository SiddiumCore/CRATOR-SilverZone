---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-09-17
tags: [crator, decision/adr, updater]
---

# ADR-006 — Manifest-based Windows updates

The running EXE cannot safely overwrite itself. A verified new staged executable acts as helper after the old process exits, replaces an exact manifest-managed set, restarts, checks exact identity/version, and restores the old complete set on failure. Config is seed-only and preserved. ZIP name alone is never a trust boundary; digest, size, paths, layout, manifest, and health are validated.

