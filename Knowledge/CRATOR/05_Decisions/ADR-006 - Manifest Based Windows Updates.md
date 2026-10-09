---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-10-09
tags: [crator, decision/adr, updater]
---

# ADR-006 — Manifest-based Windows updates

The running EXE cannot safely overwrite itself. A verified new staged executable acts as helper after the old process exits, replaces an exact manifest-managed set, restarts, checks exact identity/version, and restores the old complete set on failure. Config is seed-only and preserved. ZIP name alone is never a trust boundary; digest, size, paths, layout, manifest, and health are validated.

## Amendment: signed public releases (9 October 2026, phase 5)

The source repo remains private. Update discovery now fetches exact `release.json` bytes and
`release.json.sig` from `https://github.com/SiddiumCore/CRATOR-releases/releases/latest/download`.
There is no GitHub API call or dependency on GitHub's digest. An Ed25519 signature, selected by a
known `kid`, authenticates the entire strict v1 manifest before any field is trusted. Two release
public keys (current and backup) are provisioned in phase 8. TEST keys and a feed override are
available only in source runs; frozen builds ignore both environment switches.

The signed asset names include version and platform. Streamed byte count and SHA-256 must match
the signed values before the existing ZIP safety checks, staging, managed-path installation,
exact-version health check and complete-set rollback run. The replacement contract is unchanged.
Both discovery and installation retain the activity guard. Installation refetches signed metadata
and current licence rights, so a later pause or coverage change cannot use an earlier check.

The per-user `updates/newest.json` remembers the greatest authenticated version checked, including
blocked or uncovered releases. Older metadata is refused across restarts. Equal/older installed
versions offer no installation; `blockedVersions`, `minVersion` and missing platform assets also
prevent downloads. This schema has no expiry field: replay prevention is relative to the newest
version already seen, not a promise to detect a first-contact freeze of still-signed metadata.

Free releases, demo licences and development mode are eligible. A paid release requires
`updatesUntil` to cover 23:59:59 UTC of its release date. An uncovered manually installed paid build
becomes read-only (`update_not_covered`); the signed licence stays valid and a covered renewal
restores normal operation. IT management is stored by the agent, and either HKLM or HKCU
`Software\CRATOR\DisableUpdates` DWORD 1 overrides the setting. Neither checks nor downloads run
while disabled, including on browser mount. A policy cannot be switched off in the UI.

Signature/hash failures display: "The update could not be verified, so it was not installed."
Mac uses the same verifier and coverage rules but retains assisted replacement (ADR-007).
Authenticode certificates, integrity checking and a silent installer are later-phase gates.
