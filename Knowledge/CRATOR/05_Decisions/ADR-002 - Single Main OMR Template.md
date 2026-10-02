---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, decision/adr, omr]
---

# ADR-002 — Single Main OMR template

CRATOR exposes one production `Main` workflow using `templates/main/template.json` and its marker. Historical visible Junior/Senior selection and default-template fallbacks are retired. Hidden compatibility needed by an upstream caller must never reappear as product UI behavior. Baseline sheets must resolve to `Main` without requiring `setLayout`.

