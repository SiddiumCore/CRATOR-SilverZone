---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, decision/adr, concurrency]
---

# ADR-003 — Independent OMR and Gemini processes

Network-bound Gemini work must not slow CPU-bound OMR. They run as separate equal-priority processes with independent progress and a tracked finalizer. Successful OMR always produces outputs; sheet-level Gemini failures become blank contact fields. Stop/Quit must cancel workers and finalization without publishing premature `done` state.

