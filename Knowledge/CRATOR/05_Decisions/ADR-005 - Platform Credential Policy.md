---
type: decision
status: accepted
platforms: [windows, macos]
last_verified: 2026-10-04
tags: [crator, decision/adr, security]
---

# ADR-005 — Platform credential policy

Fresh Windows distribution includes the owner-authorized current `gemini_config.json`; it is seeded but updater-unmanaged so an installed daily-rotated key survives updates. Windows UI does not expose/edit it. Since round 3, `GET /gemini/settings` also returns `configPath`: on Windows the path of the `gemini_config.json` the agent reads, which Settings shows with "replace the file" guidance; on macOS (`sys.platform == "darwin"`) it is `null`. The response carries `configured`, `source` and `model`, never the key.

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
