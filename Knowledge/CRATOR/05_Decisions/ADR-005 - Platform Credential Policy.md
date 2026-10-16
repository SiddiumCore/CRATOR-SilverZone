---
type: decision
status: accepted
platforms: [windows, macos]
last_verified: 2026-10-04
tags: [crator, decision/adr, security]
---

# ADR-005 — Platform credential policy

**Amended 17 October 2026 (owner):** no Windows package contains a Gemini key, as the 2.0 build already does (ADR-026);
customers add their own key, which an installed copy keeps in `%APPDATA%\CRATOR\settings\gemini_config.json` and
updates never touch. Until 1.x a fresh Windows distribution included the owner-authorized current `gemini_config.json`
(seeded, updater-unmanaged). Windows UI does not expose/edit it. Since round 3, `GET /gemini/settings` also returns `configPath`: on Windows the path of the `gemini_config.json` the agent reads, which Settings shows with "replace the file" guidance; on macOS (`sys.platform == "darwin"`) it is `null`. The response carries `configured`, `source` and `model`, never the key.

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
