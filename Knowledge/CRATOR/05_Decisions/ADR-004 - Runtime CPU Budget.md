---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-03
tags: [crator, decision/adr, performance]
---

# ADR-004 — Runtime CPU budget

Detect logical processors at runtime, reserve the known JPG workload plus useful Gemini/agent/system headroom, and expose the remaining bounded OMR worker range. The server clamps submissions. This is cooperative capacity planning, not fixed Windows-reserved cores, affinity, or reduced Gemini priority.

**2026-10-03 — recommended default.** With the hybrid process × thread runner ([[Knowledge/CRATOR/05_Decisions/ADR-012 - Hybrid Process and Thread Runner|ADR-012]]) throughput keeps rising past 8 workers (28 logical processors, 400 sheets incl. start-up: 8 → 3,470/min, 16 → 4,288, 20 → 4,508, 24 → 4,363). The recommended worker count is now `min(max, max(8, min(20, round(0.65 × max))))` where `max` is the OMR budget after reserves: 18 on an idle 28-thread machine, 14 with Gemini and JPG reserves, unchanged (`min(max, 8)`) on machines with 12 or fewer logical processors. Users can still choose any value up to the budget in Settings or on the Process screen.
