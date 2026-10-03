---
type: decision
status: superseded
platforms: [shared]
last_verified: 2026-10-03
tags: [crator, decision/adr, omr]
---

# ADR-002 — Single Main OMR template

> Superseded on 2026-10-03 by [[Knowledge/CRATOR/05_Decisions/ADR-011 - Generic Template Model and Library|ADR-011 — Generic template model and library]]. The Silverzone layout is now the built-in `silverzone-olympiad` template; `templates/main` remains only for legacy runs.

CRATOR exposes one production `Main` workflow using `templates/main/template.json` and its marker. Historical visible Junior/Senior selection and default-template fallbacks are retired. Hidden compatibility needed by an upstream caller must never reappear as product UI behavior. Baseline sheets must resolve to `Main` without requiring `setLayout`.
