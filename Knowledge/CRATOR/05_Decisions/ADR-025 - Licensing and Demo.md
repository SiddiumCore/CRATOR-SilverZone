---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-26
tags: [crator, decision/adr, licensing, demo]
---

# ADR-025 — Licensing and demo

- Status: accepted
- Date: 2026-10-09
- Platforms: shared; real Mac verification in [[mac_updates]] CHG-20261009-03 and -02 (the licence client was
  numbered -01 until 13 October 2026, the same id as master's boxed-field change).
- Amended by: [[Knowledge/CRATOR/05_Decisions/ADR-028 - Self-serve Free Demo|ADR-028]] (the app starts the demo itself;
  no demo request form) and [[Knowledge/CRATOR/05_Decisions/ADR-029 - Lifetime Licence Works Offline|ADR-029]]
  (paid licences: lifetime lease, no renewal or reminder, no clock guard, no remote move).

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
fallback only. Mac uses ioreg's UUID/serial and diskutil's volume UUID: since 2.1.0 the Data volume
(`diskutil info /System/Volumes/Data`, FINDINGS F2), because `/` is the sealed system snapshot whose UUID
changes with macOS updates; `/` is still read as the previous disk part, so a state signed by 2.0.0 opens once
and is re-signed (`LicenceStore.load_state`, verified on the Mac on 26 October 2026). Drop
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

New scans share `require_scan`; existing batch operations use `require_batch`.
Stable codes and safe messages cover refusals. Template tests, calibration, design,
saved-result review and result export stay available. The runner checks locally
before reading sheets or templates (licence refusal exit **23**) and requires a
paid permission for `--contactInfoOnly`. `--self-test` is allowed. Both use the
Local AppData folder (`local_data_dir()`), including `CRATOR_LOCAL_DATA` and the fallback `CRATOR_USER_DATA`.
Templates remain in the user-data (Roaming) folder. Acceptance and pending seals live inside
`licence/state.json`; demo claims use `licence/tickets/`; statistics, metrics and crash queues
use `licence/usage/`. No licence migration is needed before the first shipped release.

## Phase 3: demo reservations and confirmation

Before launch the agent counts sheets, creates a UUID4 `runId` and reserves scans
with `/v1/demo/ticket`. It writes the signed envelope to the session work folder;
only `--ticket <path>` is passed to the child. Paid runs make neither ticket nor
seal requests. The banner uses the latest ticket balance immediately, then the
renewed lease balance after unused scans are refunded.

The runner verifies signature/type, PC and current fingerprint, clock-guard expiry,
run identity and positive `granted`. An enlarged folder is refused before reading.
A per-installation exclusive ticket claim prevents reuse, including simultaneous
processes and different output folders. Bubbles plus handwriting share one ticket.
`run.json.demo` records `runId`, `ticketId`, `granted`; `.crator/ticket.json` retains
the original envelope. Exits are **24** missing ticket, **25** invalid/expired ticket,
**26** reused ticket, **27** enlarged folder, **28** unreadable protected template.

Completed demo records are journalled. Finish, Stop and failure queue a seal request
using the number actually written (zero if none). The digest is SHA-256 of UTF-8
text made from records sorted numerically by distinct non-negative `i`, each exactly
`f"{i}:{sha256}\n"`. Hashes are 64 lowercase hex or empty. An empty batch hashes
empty bytes. Values, corrections and handwriting are excluded. A partial demo record
is promoted on Stop/failure; the former record remains in `.crator.prev`.

Pending requests, original signed permissions and OS-protected credentials are
persisted in HMAC-protected `state.json.pendingSeals`, retried with exponential
backoff (one minute to one day) and on startup. An accepted signed seal is written
to `.crator/seal.json`. A pending seal blocks only Evaluate, with a Results note.
Evaluation verifies PC, run, ticket, count and recomputed digest in the agent,
queued evaluation child and scoring pipeline. Paid evaluation accepts all batches.
Existing evaluation results remain readable. Running out of demo time/scans blocks
new batches but still permits operations on eligible existing batches.

Handwriting re-reads accept this PC's seal or ticket, use no scans and never add
new images. Before extraction each file is hashed; a changed image is skipped with
a review issue and retains the original sealed hash. Pending-seal batches may
still have handwriting read. The separate stage of a combined run verifies the
same ticket.

The independent Phase 3 review also binds ticket/seal key identity and verifies the
entire demo block against the saved signed ticket before evaluation or handwriting.
New reads cannot use a six-hour ticket beyond the demo or lease cutoff. Permanent
seal refusals stop retries, clear the prepared credential, and write a failure note
only for the matching run/ticket. Paid evaluation still accepts those batches.
Legacy text-template download/open routes obey the demo export restriction.

## Phase 3: template protection and marks

`LeaseTemplateCodec` uses AES-256-GCM with HKDF-SHA256 of the lease's 32-byte
`templateKey`, info/AAD `crator-template-v1`, and format `CRTL1` + random 12-byte
nonce + ciphertext/tag. The fingerprint is deliberately absent from the key;
the permission is already verified for this PC, and replacing a disk must not
lock templates. All decrypt/parse failures become friendly `TemplateLocked`,
including import of `.locked` files/ZIPs and copied folders. Every process with
a verified local permission registers the codec; spawned workers receive it.

New saves are protected when enforcement is on and the state is not `licensed`.
No permission means new saves need activation. Existing plain/protected templates
retain their form; snapshots retain the source form. Imports in a demo are
protected and every demo template export needs a full licence. Protected templates
cannot be exported in any state. A paid activation converts user templates once:
atomic encrypted backup, atomic plain write, identical read-back, then protected
file removal, then completion recorded in state. Failed conversions retry safely.
Run snapshots remain protected. A wrong PC/key never unlocks a file.

The process-local mark flag comes only from a verified demo permission's
`features.watermark`. Checked sheets show grey `CRATOR DEMO` at 35% opacity,
roughly 1.8% image height (minimum 14px), with 1% margins. Placement tries bottom
right, bottom left, top right, top left against mapped bubble/code/handwriting
obstacles; it uses the least-overlapping corner only if none is free. Both
evaluation PDFs mark every page in the shared footer. All Excel sheets have a
`CRATOR demo` header/footer and document comment `Made with the CRATOR demo`;
cells are unchanged. CSV, Access, crops, designer/print PDFs and compression
are unaffected. Paid/development files keep their prior output content.

## Phase 4: statistics, privacy and explicit agreement

The agent owns a schema-derived recorder; the runner never uploads statistics or
instantiates it. Numeric events are recorded at operation boundaries, never per
sheet. Handwriting results expose only numeric reader totals for the agent.
There is no arbitrary-string recorder API. Guide ids are enumerated in the same
schema; faults contain exception class and module/function metadata, never an
exception message, traceback path, sheet value or template name.

Collection requires enforcement and a known demo permission, or a paid permission
with statistics enabled. Switching paid statistics off discards buffered and
queued reports. Development mode makes no recorder, fact collection or upload.
Computer specifications are collected once per UTC day by native calls, using
the phase-2 VM verdict. Windows time-zone names map to IANA names; Mac uses
CoreGraphics, sysctl, sw_vers, ioreg and the local zoneinfo link. No host or login
name is collected. Peak memory and time offline are maxima for the day.

`licence/usage/YYYY-MM-DD.json` contains the closed report and local batch-rate
samples for its median. A process lock, atomic replacement and a 30-second flush
throttle merge independent processes safely. Counters hold only the memory lock;
hardware reads and disk writes run on a background thread. Each flush writes at
most one daily file, including at midnight; remaining days wait for the next
30-second slot. Failed writes restore only uncommitted events. An exit can lose
the last buffered window; best-effort shutdown does not bypass the write throttle.

Only completed UTC days are uploaded, once per day, with the same Python-validated
schema as the Worker. This prevents a partial day's later counts being lost after
upload/deletion. Requests contain at most 31 days and 64 KiB. Accepted snapshots
are deleted unless another process merged newer counts while the request was in
flight. Failures retry the next day; days older than 40 days are dropped. Preview
uses the exact UTF-8 serialization used by `POST /v1/telemetry`.

`legal/` remains canonical. `tools/sync_legal.mjs` copies the four policies into
the app; byte-equality tests prevent drift. The Guide renderer handles their
Markdown, internal legal links and highlighted unfilled placeholders. Settings
explains every network flow, shows the paid switch or required-demo explanation,
and opens the exact queued JSON. Guide chapter 15 explains these same choices.

Every current app activation requires an institution and an unticked agreement
checkbox. Bundled front matter supplies Terms and Privacy versions. An optional
wire object `{version, privacyVersion, acceptedAt, institution}` preserves old
clients; migration `0004_acceptances.sql` records successful online/offline
activation and explicit renewal agreement with client and server times. Strict
validation rejects extra fields, controls, malformed versions and institutions
longer than 120 UTF-16 units. Admin detail/export show history and missing records.

The Terms `acceptance` version controls re-acceptance. Missing, unauthenticated or
older local acceptance blocks new scanning while existing results remain usable.
An explicit agreement is HMAC-protected in `state.json.terms`, queued as
`pendingTerms`, and sent with the next renewal (or offline activation link).
Only a successful verified response clears the online pending acceptance.
The institution and agreement travel in licence requests, never daily statistics.

## Consequences and deferred scope

Phases 3 and 4 enforce demo reservations, confirmation, protected templates,
marks, privacy controls and recorded agreement. Signed updates have their own
phase-5 ADRs; binary integrity checking remains phase 6. A local
ticket claim is not a substitute for the later integrity checks; deliberately
modified source is outside this phase's frozen-build threat boundary.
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
`tests/test_demo_batches.py`, `test_demo_templates.py` and `test_demo_marks.py`
cover tampering, offline retry, corrections, changed images, conversion ordering,
corrupt imports, every repository template's corner placement and output marks.
The real Worker test also reads samples, confirms/refunds and races two reservations.
`tools/licensing/measure_phase3.py` measures 300-sheet paid/dev reading against HEAD,
compares images, CSV, PDF text/pages and XLSX cells/properties, and times local
ticket/seal calls, image marking and decryption. Browser checks use only loopback
and synthetic fixtures, with light/dark evidence at 1440×900.

`tests/test_usage.py` and `test_privacy_acceptance.py` cover schema parity, all
numeric names, process merges, throttling, nonblocking event recording, bounded
queues, switches, hooks and agreement gates. The shared maximal Python fixture
is validated by `licensing/worker/test/phase4.test.ts`. The privacy proof runs a
repository sample through the real agent with synthetic student/school names,
edits a response and exports it, then checks disk and wire bytes for leaks.
Real local Worker e2e verifies consent storage and telemetry eligibility.
`tools/licensing/browser_phase4_TEST.cjs` checks both themes at 1440×900 and
1280×720; its HTTP mocks block every external request. Phase-4 measurements use
the existing five-startup tool and the alternating 300-sheet baseline comparison.
