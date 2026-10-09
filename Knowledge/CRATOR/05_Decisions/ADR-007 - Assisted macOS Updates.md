---
type: decision
status: accepted-with-future-phase
platforms: [macos]
last_verified: 2026-10-09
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

## Amendment: shared signed feed (9 October 2026)

The assisted path now selects `CRATOR-<version>-mac-arm64.zip` from the Ed25519-authenticated
public release manifest, using its size and SHA-256. It shares Windows' replay, minimum-version,
rollout, coverage and lab-mode gates. `CRATOR-macOS-arm64.zip` remains a byte-identical uploaded
alias for the website's latest download link. The verified versioned archive is atomically saved
in Downloads; no installed bundle files are changed. Real Developer-ID/notarization, Keychain
and clean-Mac replacement testing remain the owner gates described above.
