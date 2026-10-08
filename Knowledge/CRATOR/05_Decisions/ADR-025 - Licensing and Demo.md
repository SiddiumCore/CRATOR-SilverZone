---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-09
tags: [crator, decision/adr, licensing, demo]
---

# ADR-025 — Licensing and demo

- Status: accepted
- Date: 2026-10-09
- Platforms: shared; real Mac verification in [[mac_updates]] CHG-20261009-01.

## Context

The phase-1 Worker signs permissions using the wire format in `licensing/CONTRACT.md`.
The local agent and the independently runnable sheet reader must enforce those
permissions without waiting for the internet at application start.

## Decision

`src/licensing/` is shared by agent and runner. Signature checks use Ed25519 over
the original decoded bytes, a known public key id, audience `crator`, version 1
and the expected signed type. Production endpoints and public keys remain empty
until phase 8. Source runs may explicitly opt into enforcement, TEST keys, a
local server and synthetic fingerprints. Frozen builds ignore those switches.

States are `dev`, `checking`, `unlicensed`, `demo`, `licensed` and `readonly`.
Development builds permit existing behaviour and make no licence network calls.
The agent checks local files and identifiers on a background thread. Only
verified signed data replaces an existing permission; failed renewal preserves
it. User-requested deactivation clears the local permission after server success.
Renewals older than 24 hours run in the background with an hourly minimum and
exponential backoff capped at a day. Day 23 starts the connection reminder;
offline permissions never renew automatically. Manual refresh remains available.

Four identifiers are independently hashed with
`SHA-256("crator-fp-v1|<part>|<value>")[:32]`. Windows uses SMBIOS, the system
volume's physical disk, and the 64-bit MachineGuid registry view; WMI is a
fallback only. Mac uses ioreg's UUID/serial and diskutil's volume UUID. Drop
placeholder values. At least two recorded parts must match; if fewer than two
were recorded, every recorded part must match. Zero recorded parts grant nothing.
VM detection uses system/BIOS text, never the hypervisor flag alone.

Time for expiry is `max(PC clock, lastSeen, issued)`. A PC more than 24 hours
behind `lastSeen` becomes read-only. Newly received signed server time replaces
the stored time, even when lower after a clock correction; the PC clock may only
raise it, with PC writes limited to once a minute during checks. Cached permissions
do not reset the persisted guard at startup. Older imported permissions cannot
erase a newer signed anchor, including when changing keys. State
has an HMAC derived from hashed parts and the install UUID; a bad HMAC retains
the UUID and resets time to the verified issue time. A cached permission with
missing or invalid state stays read-only until a signed renewal or newer file import:
otherwise removing state could revive an old expired permission with a small
clock rollback. The key is protected using
current-user DPAPI on Windows or Keychain on Mac. Writes use atomic replacement.

Agent gates share `require_scan`: batch start, handwriting re-read and evaluation
start return a stable `licence_<reason>` code and safe message. Template tests,
calibration, design, saved-result review and export stay available. The runner
also checks locally before reading sheets or templates, refuses with exit **23**,
and requires a paid permission for `--contactInfoOnly`. `--self-test` is allowed.
The evaluation child also checks locally, and queued inline evaluations repeat
the agent gate before starting. Nothing secret is passed by the agent to the runner. Both use the existing user-data
folder, including `CRATOR_USER_DATA`.

## Consequences and deferred scope

Phase 2 permits valid demos to scan like paid licences. Phase 3 adds batch tickets,
seals, counting, protected templates, watermarks and the sealed-batch evaluation
rules. Telemetry/privacy, signed updates and tamper checking remain phases 4–6.
The Worker signs active-PC and remaining-move counts from the same database
snapshot as the rights. Older permissions show an em dash for missing counts.
Offline activation asks for the key on the original PC; a stored key is masked
in the dialog and included only in the encoded website activation fragment.
An old PC can retain a valid signed permission after a remote move until it expires;
the server refuses renewal, and that unsigned failure cannot revoke signed rights.
Offline files without a stored online key are moved through support.

## Validation

Offline unit and integration tests cover signatures, identifiers, storage, clock,
states, safe errors, scan gates, runner refusal and identical sample reading.
`tests/test_licence_worker_e2e.py` starts isolated local D1/workerd with TEST keys
when `CRATOR_E2E_WORKER=1`, then activates, renews, moves and deactivates.
The Guide checker and React build validate the new chapter and UI.
