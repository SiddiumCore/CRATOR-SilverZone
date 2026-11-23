---
type: decision
status: accepted
platforms: [windows, macos]
last_verified: 2026-09-17
tags: [crator, decision/adr, access]
---

# ADR-009 — Platform-specific Access export

The product promises the same `.accdb` schema and values, not the same native implementation. (SilverZone edition,
23 November 2026: the file is a Jet 4 `.mdb`, Access 2002-2003, on Windows; the Mac helper is set to Jackcess
V2000 but was not built or run; see the addendum of
[[Knowledge/CRATOR/05_Decisions/ADR-054 - Bundle Batches, Shared Output Folders, JPG Copies on Process|ADR-054]].) Windows uses its Access/ACE path. Mac uses bundled Java 17 and Jackcess. Both publish atomically so a failed/cancelled replacement preserves the previous valid database, and both are verified against the CSV contract.

