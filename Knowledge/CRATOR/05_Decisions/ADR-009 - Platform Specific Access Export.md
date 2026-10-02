---
type: decision
status: accepted
platforms: [windows, macos]
last_verified: 2026-09-17
tags: [crator, decision/adr, access]
---

# ADR-009 — Platform-specific Access export

The product promises the same `.accdb` schema and values, not the same native implementation. Windows uses its Access/ACE path. Mac uses bundled Java 17 and Jackcess. Both publish atomically so a failed/cancelled replacement preserves the previous valid database, and both are verified against the CSV contract.

