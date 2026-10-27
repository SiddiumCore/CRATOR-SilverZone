---
type: architecture
status: current
platforms: [windows, macos]
last_verified: 2026-09-17
tags: [crator, architecture/updater]
---

# Updater architecture

## In-house edition feed

The in-house edition reads only `https://github.com/SiddiumCore/CRATOR-SilverZone/releases/latest/download`
([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]): a private repository the owner makes public while company PCs update. It never reads the product feed
below, whose releases would replace this edition. Without licensing, every signed newer release counts as covered.

## Shared release feed

Both platforms use the latest stable semantic-version GitHub Release. Drafts/prereleases are not production updates. A shared latest tag should contain exactly one canonical asset per supported platform:

- `CRATOR.zip`
- `CRATOR-macOS-arm64.zip`

## Windows automatic update

Windows streams and verifies the exact `CRATOR.zip`, validates digest/size, archive safety, roots, manifest identity/version, managed/seeded paths, then uses a staged helper to replace the managed set. It restarts on the same host/port, requires exact app identity/version health, and rolls back the complete set on failure. Installed Gemini config is preserved.

## macOS assisted update

The current safe Mac design checks release metadata and performs a verified download of the stable Mac asset, but does not overwrite the running `.app`. The UI guides the user to quit CRATOR and replace `CRATOR.app`. Application Support and Keychain data live outside the bundle and are designed to persist; the final signed/notarized replacement test must still prove production Keychain continuity.

The Mac API reports whether the downloaded archive was actually opened instead
of inferring success. Terminal update state is persisted best-effort so a status
write failure cannot erase the truthful in-memory failure/download result. The
Apple-silicon gate verified current-version, busy-work, failure, and
unchanged-app behavior; tests cover exact-asset download/digest/open handling.
A true newer-version download and manual signed-app replacement, including
production Keychain persistence, remains a release gate.

Automatic Mac replacement is a future phase requiring an actual-Mac implementation and verification, preferably Developer-ID signing, notarization, stapling, and a standard bundle updater such as Sparkle. Do not reuse the Windows per-path updater inside a signed app bundle. Do not claim smooth unattended updating while the app remains ad-hoc signed.

See [[Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates|ADR-006]], [[Knowledge/CRATOR/05_Decisions/ADR-007 - Assisted macOS Updates|ADR-007]], and [[Knowledge/CRATOR/04_Runbooks/Update Test Rollback and Recovery|Update, Rollback, and Recovery]].
