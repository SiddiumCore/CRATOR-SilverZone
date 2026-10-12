---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-13
tags: [crator, decision/adr, licensing]
---

# ADR-029 — Lifetime licence: activate once, then no internet

- Status: accepted
- Date: 2026-10-13
- Amends: [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025 — Licensing and demo]] (30-day
  renewal, day-23 reminder, clock guard for paid licences, self-service moves) and the
  [[Knowledge/CRATOR/02_Product/Launch Plan|Launch Plan]] points 10 and 17.
- Source: `329c088` (source), `8abf009` (UI build) on `launch`.

## Context

The owner set the product terms on 13 October 2026: CRATOR is a one-time purchase (₹38,000 including GST, $499
outside India), one licence for one PC, for life, with 1 year of updates included and an optional updates renewal
after that. Everything runs on the PC except the optional Google AI reader. Asked whether a bought copy should ever
need the internet again, the owner chose **"Activate once, then offline forever"**, knowing that a refunded,
moved, reset or cancelled licence can then only be stopped on a PC when that PC goes online.

## Decision

**Server.** Paid online leases last `PAID_LEASE_DAYS` (36,500 days) or until the key's `valid_until`; offline
licence files (QR route) last `OFFLINE_DAYS` (36,500) and never beyond `valid_until`. Demo leases keep
`LEASE_DAYS` (30). Activating a paid key that is in use on another PC returns `release_first` (409): the remote
"Move here" seat move is removed, because with lifetime leases the old PC would keep working forever. Releasing on
the old PC (`/v1/deactivate`, counted as a move, 2 a year by default) is unchanged; the owner can still reset a PC
in the admin panel. A paid PC whose seat is no longer active (released or reset) receives a **signed cancellation**
at its next renewal; network or server errors never cancel. An offline licence file can renew and release by
presenting the file itself; the server verifies it with public keys only (`LEASE_VERIFY_KEYS`, both licence public
keys), so retired private signing keys never need to stay online.

**App.** A paid lease without `valid_until` never becomes read-only for lack of internet and ignores the clock guard
(a dead CMOS battery on an offline exam PC must not lock the school out), but still respects its own signed
`expires` against the plain PC clock, so only leases the server issued as lifetime are lifetime. No day-23
reminder; a silent renewal runs only when the PC happens to be online (so updates renewals, resets and
cancellations can reach it). Settings → Licence shows "Works without internet: Always" (or the `valid_until`
date). The activation dialog's Move here path is replaced by plain release-first guidance; "Move this licence to
another PC" says it needs the internet once.

## Consequences

- No internet after activation; schools with offline exam PCs can activate once with a phone hotspot or the QR
  licence file.
- A refund (48 hours) needs the PC online so the licence can be released; the website, Terms and Refund policy say
  so.
- A licence that is cancelled, refunded or reset keeps working on a PC that never connects again. Recorded in
  `licensing/worker/SECURITY_REVIEW.md` as accepted.
- After a licence signing-key rotation, keep the old public key in `LEASE_VERIFY_KEYS` (never the private key) so
  older offline files can still renew and release.

## Verification (13 October 2026)

Worker typecheck and 594 Vitest tests, 63 deploy-checker/Sheet tests; 273 app licensing tests (lifetime leases stay
usable with the clock 20 years back or 10 years forward; an expired signed lease is refused; demos keep the clock
guard; release-first guidance; signed cancellation); web build, 9 tests and the headless dialog check at 1280 and
390 px. Not yet deployed: the Worker needs migration 0005 and the new vars (`PAID_LEASE_DAYS`, `OFFLINE_DAYS`,
`LEASE_VERIFY_KEYS`) on the next deploy.
