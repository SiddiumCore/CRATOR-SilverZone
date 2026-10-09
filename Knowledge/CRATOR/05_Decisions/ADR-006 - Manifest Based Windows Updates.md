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

The PC-local `updates/newest.json` in Local AppData remembers the greatest authenticated version checked, including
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

## Amendment: immutable v2 Windows layout (9 October 2026, phase 6b-2a)

This amendment supersedes the flat-layout managed-file swap above. A stable root `CRATOR.exe`
launches `versions/<version>-<build>/CRATOR.exe` through `current.json`, whose exact fields are
`active` and `previous`. Both are validated version references. V1/source copies require
"Download the new version from the website." There is no in-app migration.

The ZIP contains only the bootstrap, one complete version directory and a strict schema-2
`update-manifest.json`. Managed paths are derived from the validated version/build; arbitrary paths
are refused. The signed public feed authenticates ZIP bytes; the signed payload inventory is checked
before any new code runs, and checked again after copying onto the install volume. Additional
unlisted assets are refused in update candidates (the ordinary runtime verifier still permits
non-code extras). The installed bootstrap is never replaced: its digest must match the manifest,
or CRATOR says "Install the new version from the website."

The existing trusted agent runs the helper. `update.lock` is a non-shared file handle inherited from
preparation through commit, without an unlocked gap. The helper excludes itself and waits for the
old agent, all its tracked children and any processes running payload executables under `versions`.
A timeout leaves the pointer unchanged and retains a pending journal for recovery.

`update-state.json` is bounded ASCII JSON with exactly seven string fields: `phase`, `oldActive`,
`oldPrevious`, `newActive`, `version`, `build`, `nonce`. Phases: `prepared`, `waiting`, `switched`,
`started`, `committed`, `rolled_back`. Files are flushed before same-volume Windows
`MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH)` replacement. Incoming payload files are flushed
before directory finalization. Pointer replacement and candidate startup have separate crash-test
boundaries so a crash before phase recording is covered.

The candidate joins a Windows job before its suspended initial thread resumes. The helper's death
kills uncommitted candidate children; commit releases the job. Health requires status/app identity,
exact version/build, its random 32-hex nonce and completed integrity. `/health` keeps all prior fields
and adds `nonce`; an ordinary start reports an empty nonce.

Failure stops the candidate tree, restores the entire old pointer atomically, verifies/restarts the
old payload and records rollback. The stable launcher waits for a live lock and then restores every
nonterminal journal to its recorded old pointer, including when `current.json` is damaged. It never
deletes files or guesses the newest directory. Committed/rolled-back journals are terminal.
Pruning occurs only after commit and retains current and previous known-good. Locked obsolete
versions survive for retry on a later committed update. Abandoned incoming/staging copies are retained
for controlled later cleanup; the launcher does not clean them.

Signed feeds, greatest-seen receipts, current-version floor, coverage, rollout pauses, install-time
rechecks, total deadlines and IT management remain in force. Mac remains ADR-007's assisted update.
Nuitka payloads, installer initialization, clean-machine smoke tests and full build gates remain 6b-2b.
