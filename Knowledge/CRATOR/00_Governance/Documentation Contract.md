---
type: governance
status: current
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, governance/documentation]
---

# Documentation contract

## Purpose of each source

- [[Current_Progress]] is the short, first-read operational handoff: current version, artifacts, active work, critical invariants, and release state.
- [[Knowledge/CRATOR/CRATOR|CRATOR]] and its linked notes contain durable explanations, decisions, runbooks, and solved problems.
- The in-app **Guide** (`web/src/guide/content/*.md` and `web/src/guide/shots/*.webp`, shown at `#/guide`) is the user-facing documentation: what every screen, button, option, shortcut and message does, in plain words for teachers and office staff. It is a documentation source like this vault, written to the format in [[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]] ([[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]]).
- [[mac_updates]] is a temporary parity queue. It is not a historical log.
- [[macos/Mac_Progress|Mac Progress]] records what was actually built and tested on macOS.
- [[Full_History_progress_Do_Not_delete]] is an immutable archaeology source. Do not treat old JR/SR or legacy packaging behavior as current.

## Rules

1. Code and tests are authoritative. If they disagree with a note, report the conflict and repair the canonical note.
2. One fact has one canonical owner. Link to it instead of copying it into many notes.
3. Replace obsolete current facts; do not append a second “current” section.
4. Record rationale in an ADR, operational steps in a runbook, and symptoms/root cause/fix in a challenge note.
5. Add `last_verified`, `status`, and `platforms` properties to durable notes.
6. Never store or quote API keys, credentials, tokens, or secret values here.
7. A Windows change with possible Mac impact must create or update [[mac_updates]] until verified on a real Mac.
8. When parity is confirmed, fold the lasting lesson into this vault, update [[macos/Mac_Progress|Mac Progress]], and reset the completed queue item.
9. Any change to a screen, button, option, label, shortcut or user-visible message updates its Guide chapter in the same change, and re-captures an affected screenshot with the synthetic demo data (`tools/guide`); never with real student data. `node tools/guide/check_content.mjs` must report no problems.
10. The vault describes design and operation for maintainers; the Guide describes use for end users. Link or summarise rather than copying the same behaviour into both at length; when they disagree, the code wins and both are corrected.

See [[Knowledge/CRATOR/00_Governance/Obsidian and LLM Guide|Obsidian and LLM Guide]] for navigation and handoff order.

