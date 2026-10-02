---
type: decision
status: accepted-with-future-phase
platforms: [macos]
last_verified: 2026-09-17
tags: [crator, decision/adr, updater]
---

# ADR-007 — Assisted macOS updates

The current Mac updater checks and verifies the canonical `CRATOR-macOS-arm64.zip`, then guides manual replacement of the complete `.app`. It does not adapt Windows managed-path replacement or claim unattended updating.

The local packaged gate verified the production release check at the installed
version, active-work rejection, failure/cancel contracts, exact asset selection,
and that the running app is not modified. Unit/integration coverage verified the
streamed size/digest, atomic Downloads publication, truthful archive-open result,
and terminal-state persistence. Because no newer release or private test channel
was published, an end-to-end newer-version download/open/manual replacement was
not performed and remains required before public release.

Automatic replacement is deferred until a Mac-native solution is Developer-ID signed, notarized, stapled, preserves bundle signatures/symlinks, handles `/Applications` permissions, health-checks the new version, and rolls back. Sparkle is the preferred future design. Production signing and a clean-Mac replacement test are required before changing this status.
