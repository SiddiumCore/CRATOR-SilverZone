---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, decision/adr, performance]
---

# ADR-004 — Runtime CPU budget

Detect logical processors at runtime, reserve the known JPG workload plus useful Gemini/agent/system headroom, and expose the remaining bounded OMR worker range. The server clamps submissions. This is cooperative capacity planning, not fixed Windows-reserved cores, affinity, or reduced Gemini priority.

