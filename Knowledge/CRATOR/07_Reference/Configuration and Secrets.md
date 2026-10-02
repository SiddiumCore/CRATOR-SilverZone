---
type: reference
status: current
platforms: [windows, macos]
last_verified: 2026-09-17
tags: [crator, reference/config, security]
---

# Configuration and secrets

## Windows

- Development reads root `gemini_config.json`; package reads `CRATOR_Files/gemini_config.json`.
- Owner authorizes including the real current config in each fresh Windows ZIP.
- Manifest treats it as seeded/unmanaged, so automatic updates preserve the installed file.
- Example config stays blank.
- UI displays configuration state/concurrency, not key-edit controls.

## macOS

- Package seed is exactly `{"gemini_api_key": ""}`; pre-build and post-build
  verification reject any other schema.
- Environment credential has highest priority; the login Keychain is native managed storage; if neither is configured, Gemini remains disabled.
- macOS never reads the Windows root/package `gemini_config.json` as a credential fallback.
- Application Support resources are external to the app bundle. Keychain CRUD passed locally; a cross-ad-hoc replacement retained the item but waited for authorization. Seamless access after replacement of the final Developer-ID-signed/notarized app remains a release acceptance test.

## Universal rules

- Never print, log, quote, embed in notes, or expose secret values through APIs.
- Verification may compare presence/length or safe digest equality internally without displaying the value.
- Never copy a credential from an incoming snapshot or Windows package into the Mac bundle.
- Do not embed a GitHub personal access token; release checks use the public feed unless a future authenticated service is deliberately designed.
