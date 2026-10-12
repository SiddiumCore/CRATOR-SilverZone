# CRATOR licence API contract v1

All times are integer Unix seconds in UTC. Requests and normal responses use UTF-8 JSON with
`Content-Type: application/json`; the documented admin CSV responses use `text/csv`. Normal request
bodies are limited to 16 KiB and telemetry to 64 KiB. Unknown routes return a JSON 404.

Every error has this shape:

```json
{"error":"bad_request","message":"The request is not valid.","field":"fp"}
```

Stable public error codes are `bad_request`, `key_format`, `key_not_found`, `key_paused`,
`key_revoked`, `key_expired`, `release_first`, `no_seats`, `no_moves_left`, `not_activated`, `not_allowed`,
`demo_used_on_pc`, `demo_busy`, `demo_ended`, `no_scans_left`, `count_too_large`, `ticket_not_found`,
`ticket_mismatch`, `seal_mismatch`, `rate_limited`, `payload_too_large`, and `server_error`.
Rate-limit errors use HTTP 429 and include integer `retryAfter` seconds.

## Signed envelope

Anything granting a right is returned as:

```json
{"payload":"<unpadded base64url UTF-8 JSON>","sig":"<unpadded base64url Ed25519 signature>","kid":"<key id>"}
```

Verify `sig` over the decoded payload bytes before parsing those bytes as JSON. Payload JSON is
canonical (object keys sorted recursively, no insignificant whitespace), but verifiers must always use
the original decoded bytes. Every payload includes `aud:"crator"`, `t` (`lease`, `ticket`, or `seal`),
`v:1`, and `serverTime`. The envelope `kid` selects the public key. Lease payloads also carry `kid`.

## Licence keys and common input

Displayed keys are `CRTR-AAAAA-AAAAA-AAAAA-AAAAA`, using Crockford base32 without `I`, `L`, `O`, or
`U`. Input is uppercased; spaces, dashes, and a leading `CRTR` are removed; `O` becomes `0`; and `I`
or `L` becomes `1`. The final character is
`ALPHABET[SHA-256(ASCII(first 19 characters))[0] & 31]`.

Public calls identify an installation with UUID `install` and a PC with:

```json
{"fp":{"uuid":"<32 lowercase hex or empty>","disk":"","guid":"","board":""}}
```

At least one fingerprint part is required. Activate and renew also send `vm`, `app`, and `os`:

```json
{
  "vm":{"is":false,"vendor":""},
  "app":{"version":"1.2.3","build":"stable-1","platform":"win-x64"},
  "os":{"name":"windows","version":"11","build":"26100"}
}
```

`platform` is `win-x64` or `mac-arm64`; `os.name` is `windows` or `macos`.

### Optional recorded acceptance

Activate, renew and offline activation accept this optional object:

```json
{
  "terms": {
    "version": "2026-10-2",
    "privacyVersion": "2026-10-2",
    "acceptedAt": 1791504000,
    "institution": "TEST School"
  }
}
```

The object has exactly those four fields. Versions use `YYYY-MM-N`, a valid
month and revision 1..999, with no leading/trailing whitespace. `acceptedAt` is
an integer 1..253402300799 (client UTC seconds). Institution is trimmed, nonempty,
at most 120 UTF-16 code units, with no C0/C1 controls or unpaired surrogates.
Missing `terms` remains valid for old activation/renewal clients; `/v1/demo/start` requires it (`bad_request`, field `terms`); explicit null or malformed values
are refused before activation/renewal writes. Versions need not match the
server's current draft, allowing staggered client releases.

Migration `0004_acceptances.sql` records a row for every successful activation
carrying `terms`, including repeat activation, and every distinct renewal agreement.
Columns are `id`, `key_id`, `pc_id`, `install`, `terms_version`, `privacy_version`,
`accepted_at` (client), `received_at` (server) and `institution`. Failed requests
do not record consent. Consent is separate from daily telemetry and never added
to signed rights. Renewal retries with the same key, PC, install, versions, institution
and client acceptance time retain one row; an atomic indexed insert handles concurrent retries.
Repeat activation still records a fresh history row.

The current app always sends explicit agreement on online/offline activation.
Bundled front matter supplies `version`/`privacyVersion`; Terms `acceptance`
identifies the oldest acceptable agreement. HMAC-protected local state retains
`terms` and queues re-agreement as `pendingTerms` for the next renewal. Missing,
damaged or older consent blocks new scans; existing results remain available.
Offline-only clients carry new agreement in the next generated activation link.

## Public routes

- `POST /v1/activate`: common online fields plus optional boolean `move` and `terms`; returns `{lease}`.
- `POST /v1/renew`: common online fields plus optional `terms`; returns `{lease}`. Paused/revoked keys receive an
  authenticated lease carrying that status. An inactive paid seat receives signed `status:"revoked"`
  for that PC without changing the key's status. Demos still require an active seat.
- `POST /v1/deactivate`: `key`, `install`, `fp`; paid only; returns `{ok:true,movesLeft}`.
- `POST /v1/demo/ticket`: `key`, `install`, `fp`, UUID `runId`, and integer `count` 1..100000;
  returns `{ticket}`. The ticket payload contains `ticketId`, `runId`, `keyId`, `pcId`, `granted`,
  `expires`, `scansLeft`, and `demoEndsAt`.
- `POST /v1/demo/seal`: `key`, `install`, `fp`, `ticketId`, UUID `runId`, integer `used`, and a
  64-lowercase-hex `digest`; returns `{seal}`. The seal payload contains those identities plus `used`,
  `digest`, and `sealedAt`. An identical repeat returns the identical stored envelope.
- `POST /v1/telemetry`: `{install,reports}` with at most 31 daily reports. The exact closed schema is
  [`schema/telemetry.v1.json`](schema/telemetry.v1.json). Days may not be future dates or more than 40
  days old. The whole request is rejected on the first bad field; success is `{ok:true,accepted:n}`.
  Only installations that hold or previously held a seat are eligible. Unknown installations receive
  `{ok:true,accepted:0}` and create no telemetry or installation-specific rate rows. An IP rate-limit
  row may still be updated. For an unknown report property, `field` names the containing object's
  `additionalProperties` rule; arbitrary property names are never echoed.
- `POST /v1/offline/activate`: `key`, `fp`, `install`, URL-safe `nonce`, `app`, and optional `terms`; paid keys with
  offline rights only; returns an offline `{lease}`.

Only offline activation allows website CORS and the configured `SITE_ORIGIN` preflight.
`POST /v1/demo/start` is an app route without website CORS. Its body contains
`install`, `fp`, `vm`, `app`, `os` (the common online input without `key`) and
required `terms`. It returns `{key: "CRTR-XXXXX-XXXXX-XXXXX-XXXXX", lease}`.
The returned key is stored using the same protected local storage as an activated
key and works with renewal, tickets and seals.

Every validated call uses `demo-start-ip-day` (10/day/network), including resumes.
An active, usable demo seat on the matched PC resumes its existing key and refreshes
the install/last-seen fields without consuming the global cap. A used PC with no
usable demo and no owner allowance receives `demo_used_on_pc` (403), including
after its demo ends. New app-created keys are counted over the previous 86,400
seconds; `DEMO_STARTS_PER_DAY` defaults to 300. At the cap, `demo_busy` (503) says
“Free demos are busy right now. Please try again later, or contact us.” Owner keys
and resumes do not count; app origins remain counted after conversion.

Migration `0005_self_serve_demo.sql` adds `keys.origin` (`admin` by default, or
`app`) and an `(origin,created_at)` index, and removes the obsolete request table.
The former public request and admin request routes return 404; request exports
are no longer supported. Key insertion, eligibility, seat assignment and owner
allowance consumption happen in one serialized D1 batch, so races cannot create
orphan keys or double demos. An owner's “Allow another demo” is consumed exactly
once by a new free start or a new owner-issued non-repeat demo key; resumptions
and keys with `allow_repeat_demo=1` preserve their existing behavior.

### Demo record digest and client storage

The seal digest is SHA-256 of UTF-8 text built from all sheet records sorted numerically by
`i`. Each contributes exactly `f"{i}:{sha256}\n"`. `i` is a distinct non-negative integer;
`sha256` is 64 lowercase hex characters or the empty string for an unreadable image. An empty
batch hashes the empty byte string. Values, review corrections, status and handwriting are
excluded, so correcting a response never invalidates its seal. `used` is the number of records
written, including error records; it must not exceed the ticket's `granted`.

The agent reserves scans before launching a demo batch. The runner independently checks the
ticket and refuses an enlarged folder before reading. `run.json.demo` binds `runId`, `ticketId`
and `granted`; the signed envelopes are `.crator/ticket.json` and `.crator/seal.json`.
Stopped or failed runs seal their completed records, returning the unused reservation.
An offline seal request is persisted in HMAC-protected `state.json.pendingSeals`, with its
original signed permission and OS-protected credential; retries use exponential backoff and
also run at the next start. No secret is passed on the command line. Evaluation in a demo
requires the original signed ticket and a matching PC, key, run, grant, count and digest.
New reads also enforce the earlier of the ticket expiry, demo end and cached lease expiry.
Paid evaluation does not require these files.

Permanent seal refusals (`not_allowed`, `ticket_not_found`, `ticket_mismatch`, `seal_mismatch`,
`key_revoked`, `key_not_found`) remove the queued request and its prepared credential. If the
folder still has that run and ticket, `.crator/seal.failed.json` records `{runId,ticketId,code}`
and replaces the pending note. Temporary errors retain backoff. Demo Evaluate reports
`demo_seal_failed` for a matching failure note; paid Evaluate still works without a seal.

Fixed-window rate limits use HMAC identifiers, never the plain key or IP:

| Route | Limit |
| --- | --- |
| activate | 20/hour/IP; 50/day/key |
| renew | 30/day/install |
| deactivate | 30/day/IP; 10/day/key |
| demo ticket | 600/hour/key |
| demo seal | 1200/hour/key |
| telemetry | 200/day/IP; 20/day/eligible install |
| offline activate | 20/day/IP |
| free demo start (including resume) | 10/day/IP |

Seat acquisition, demo initialization and activation events are committed together. Self-service
deactivations recheck the 365-day budget inside the D1 transaction. Reinstalling preserves historical
installation eligibility for telemetry. New PC template keys use standard padded base64; existing
PC template keys are retained unchanged.

### Daily statistics client rules

The client validates each report locally against the same closed JSON schema as
the Worker. Guide chapter ids are an enum of bundled chapters, including `privacy`;
Time zones must be one of the bundled known IANA names (including `Etc/GMT+12`);
relative user paths are refused, and unknown native values become `UTC`. Faults
contain code/class/module/function/count only. Neither licence acceptance nor
institution belongs in a report.

Only completed UTC days are queued for upload. This avoids replacing a partial
day and then losing later counts after deleting an accepted file. The agent makes
at most one attempt per UTC day when online, after recording an atomic attempt
marker; failures retry the next day. It selects the oldest reports, up to 31 days
and 64 KiB of UTF-8. Accepted days are deleted, except a newer concurrent snapshot
is retained for the next replacement upload. Reports older than 40 days are
discarded. Today's report is retained for tomorrow. No batch waits for an upload.

`GET /api/usage/preview` is a local-agent endpoint returning the exact formatted
UTF-8 bytes (`sort_keys`, two-space indentation, no ASCII escaping) the telemetry
client would send, with `Cache-Control: no-store`. Disabled collection returns an
empty `reports` list and sends no request. Paid users may turn collection off;
demo users cannot. Turning it off deletes buffered and queued daily statistics.

## Lifetime paid licences and moves

The owner accepted this policy on **13 October 2026** for an internet-free product.
Paid activation and renewal use `PAID_LEASE_DAYS` (default `"36500"`) when `validUntil`
is null; otherwise online expiry is exactly `validUntil`. Offline files use
`OFFLINE_DAYS="36500"` in every environment, capped at `validUntil`. Demo online
leases use `LEASE_DAYS="30"`, capped at the demo end and any licence end.
All timestamps remain integer Unix seconds, including values beyond 2^32 seconds.

Server-issued 100-year paid grants with `validUntil:null` provide lifetime use and
clients display **Works without internet: Always**. They require no renewal or clock
anchor, but the plain PC time must remain before the grant's own signed `expires`.
Older 30-day online leases and 365-day offline files do not become lifetime merely
because `validUntil` is null. Other paid keys display `validUntil` and retain the full
clock guard and untrusted-state checks. Paid renewal is
silent and opportunistic with backoff; failures never remove cached rights or nag.
Updates coverage is separate and can be renewed without ending the licence.

`POST /v1/activate` with `move:true` is refused for paid keys with HTTP 409,
`release_first`: "This licence is active on another PC. On that PC, open Settings
→ Licence → Move this licence to another PC, then activate here. If that PC no
longer works, contact us." No seat or move event changes. Without `move`, a full
key returns `no_seats`. The remote seat-takeover SQL path has been removed.
Release on the old PC first, then activate on the new PC. `/v1/deactivate` still
counts one self-service move (default two per rolling year). Owner reset PC stays.
Activation, release and a refund need an internet connection once; the QR/file
route can activate a PC using another device's connection.

An imported offline file can authenticate optional `/v1/renew` and `/v1/deactivate`
by sending `lease` (the original signed envelope) instead of `key`, with the other
route fields unchanged. The server verifies its signature using `LEASE_VERIFY_KEYS`,
a non-secret JSON map of kid to base64 raw 32-byte Ed25519 public key, before parsing
it. Production includes both licence public keys from `src/licensing/keys.py` and
refuses `test-` kids. Signing still uses `SIGNING_KEYS`; retired private keys never
need to stay online. Keep their public keys so old offline files remain verifiable.
The server requires a paid offline lease and matches its key/PC IDs
against the database and request fingerprint. Renewal retains `offline:true`.
This additive input avoids storing the activation key in a licence file. Existing
key-based calls remain valid. No new lease fields or schema version are needed.

Revoked, paused, refunded, reset or moved licences keep working on a PC that never
goes online again. Owner changes take effect only at a later successful online
check. A successful release clears that PC's local grant immediately. An offline
PC can retain old signed rights indefinitely; this is the accepted trade-off.

## Lease payload

A lease contains `t`, `v`, `aud`, `kid`, `keyId`, `type`, `licensee`, `pcId`, `install`, the server's
stored `fp`, `issued`, `expires`, nullable `validUntil`, nullable `updatesUntil`, `seats`, `offline`,
`status`, `features`, nullable `demo`, `templateKey`, `blockedVersions`, and `serverTime`.

New leases also contain `seatsUsed` (active PCs on the key) and `movesLeft` (remaining paid moves
in the rolling 365-day window; null for demos). These counters and the licence rights are read from
the same database snapshot. Clients accept older leases without them and display an em dash.
Every newly accepted signed `serverTime` replaces the client's `lastSeen`, including a lower time
after clock correction; the PC clock may only raise it. Reading the cached lease again at startup
does not lower the persisted clock guard.
For demos and paid keys with `validUntil`, a missing or invalid clock state does not grant
scanning from a cached lease; a fresh signed renewal or a newer file restores its clock anchor.
A paid key with no `validUntil` skips the clock guard and untrusted-state check, but
expires when the plain PC time reaches its signed `expires`. No clock-guard arithmetic
or persisted/signed time anchor participates in that expiry comparison. Fingerprint,
signature, status, integrity, terms and update entitlement checks still apply. Imported
leases older than the cached signed issue time are refused, including another key's
lease, so changing keys cannot replay an old clock anchor. The signed issue time
still anchors the clock when state is reset.

Paid features are `{evaluateAny:true,exportTemplates:true,watermark:false,ai:true}`. Demo features use
false, false, true, true respectively. Demo details are `startedAt`, `endsAt`, `scansTotal`,
`scansLeft`, and `vm`. Lease expiry never exceeds the licence end; demo expiry also never exceeds the
demo end.

## Admin JSON API

Admin requests must use `ADMIN_HOST` and a valid RS256 Cloudflare Access JWT. Admin-email principals
may use every route. Named export service-token principals may use only `GET /admin/api/overview` and
`GET /admin/api/export`. Production has no bypass.

Routes are: overview; list/create/detail/reveal/patch/convert/replace keys; deactivate a key PC;
PC detail/allow-demo; usage; release-policy get/put; audit; and
export. Create accepts `count` from 1 to **100 per request** and `?format=csv`. Export tables are `keys`, `pcs`, `seats`,
`usage`, and `acceptances`, in JSON or CSV, and never include plain licence keys or PC template keys.
Admin date inputs are Unix seconds or null. Every write and every reveal creates an audit entry without
the plain key.
CSV fields that could execute spreadsheet formulas are prefixed with an apostrophe; JSON keeps the
original text. The free-demo institution retains its full 120-character text in the terms record;
the key/lease school label is capped at 80. Lowering `demoScansTotal` below already-used scans
returns `bad_request` and preserves the balance. Query pagination uses bounded integers; malformed
values return `bad_request`.

Customer PATCH is sparse: omitted customer fields are retained, an empty string clears a field,
and audit changes contain only changed values. `resetMoves:true` sets nullable `moves_reset_at`;
events remain in history. Every move counter uses events strictly after
`max(serverTime − 365 days, moves_reset_at)` (null means no reset). Key detail returns `movesLeft`,
seats, recent tickets/events and an audit trail; list/export keys include `moves_left`.
Key detail also returns bounded `acceptances` and `acceptancesNext`, using the
same `seatsLimit`/`seatsOffset` bounds. Each seat includes its latest acceptance
versions, institution and client time, selected by indexed SQL; null versions
display **Not recorded**. History and exports retain earlier rows.

`GET /admin/api/settings` is owner-only and returns `downloadUrl` (`SITE_ORIGIN + /download/`),
`demoScans`, `demoVmScans`, `demoDays` and `movesPerYear`. The overview includes `activePaidPcs`
(also named `activeSeats` for compatibility), excluding paused, cancelled and expired paid keys.
The overview also returns `demosStarted: {day, days7, days30}`, counting app-origin keys
created in those rolling windows (including keys later converted to paid), and `demoStartsPerDay`,
the configured `DEMO_STARTS_PER_DAY` cap (default 300). `day` counts keys with
`created_at > now - 86400`, the same rolling 24-hour window as the start cap. The panel warns
at 80% of the cap and shows a stronger notice at the cap; running demos and licences are
not affected. The former request count is removed. Key list/detail/export
include `origin`; list filtering accepts `origin=admin|app`.
Scans merge daily report totals and completed/reserved demo ticket totals per key/day, retaining
the larger value so reported demo scans do not count twice after conversion. Usage includes
daily named feature counters and its response includes `serverTime` for the chart's UTC days.
Version and OS counts are daily report counts, not a census of currently connected PCs.

The static owner panel is served only on `ADMIN_HOST`, after the same authentication as the admin
API; service-token principals cannot read it. All panel responses have no-store, nosniff,
no-referrer and a CSP that forbids inline scripts/styles and framing. The public host returns a
JSON 404 for all panel paths. Root, `/admin/` and `/index.html` open the panel; pages use URL hashes
containing only page names and key ids, never full keys.


The owner panel accepts up to 10,000 keys and creates them in sequential requests of 100. It stops
on the first error and keeps all successfully returned keys together for copying/download.

Exports are paged: `limit` defaults to 500 (maximum 1,000), `offset` defaults to 0. JSON returns
`{table, rows, limit, offset, next}`, with `next:null` at the end. CSV repeats the column header on
each nonempty page; `X-Next-Offset` is present only when another page exists. Keep the first header
when joining CSV pages. An offset beyond the end returns an empty page. Stable ordering uses a
unique tie-breaker, but pages do not constitute a database snapshot across concurrent writes.

Release-policy lists and PC seat history accept `limit` (default 100, maximum
1,000) and `offset`, and return `next`. Key detail uses `seatsLimit` (default 100, maximum 1,000),
`seatsOffset`, and `seatsNext`. Recent ticket/event/audit bounds remain 50/100/100. There may be at
most 100 blocked release versions; attempts to add another return `count_too_large`. An oversized
legacy blocked set also prevents a lease being issued, rather than dropping a blocked policy.

Usage returns at most 400 daily SQL aggregates; raw report JSON is never decoded by the Worker.
Overview ticket/report scan merging also happens in SQL. See the Worker's **CPU budget** table for
all route bounds and the limits of local wall-time measurements.

Free-demo abuse protection uses the existing fingerprint match and `pcs.demo_used`,
the 10/day/network limit and the rolling global cap. VM demos retain 1,000 scans
instead of 10,000; both last seven days, count server-issued batch tickets and
keep demo output marks. A person who fakes hardware IDs can appear as another
PC; the network and global caps bound that abuse.
