---
type: decision
status: accepted
platforms: [windows, macos]
last_verified: 2026-09-17
tags: [crator, decision/adr, security]
---

# ADR-005 — Platform credential policy

Fresh Windows distribution includes the owner-authorized current `gemini_config.json`; it is seeded but updater-unmanaged so an installed daily-rotated key survives updates. Windows UI does not expose/edit it.

Mac distribution contains a blank seed. Environment credentials take precedence
and the login Keychain provides native managed storage; if neither exists,
Gemini remains unconfigured. macOS never falls back to the Windows root/package
`gemini_config.json`. Secret values never appear in API responses, subprocess
arguments, logs, documentation, or validation output.

Native Keychain create/read/replace/delete passed in the local packaged Mac
gate. A disposable cross-build replacement retained the item, but the new
ad-hoc signature waited for macOS authorization. Seamless access through
replacement of a stable Developer-ID-signed and notarized app remains a public-
release acceptance test because Keychain access depends on signing identity and
the designated requirement.
