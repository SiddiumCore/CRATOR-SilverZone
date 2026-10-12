# Phase 1 independent security review

## Lifetime policy accepted on 13 October 2026

The owner accepted permanent offline paid use for an internet-free product on
**13 October 2026**. Revoked/refunded/moved licences keep working on a PC that never
goes online again. Paused and reset licences also keep working offline indefinitely.
This section supersedes the historical remote-move and short-lease assumptions below.

Paid online grants use `PAID_LEASE_DAYS=36500` unless an explicit `valid_until` sets
expiry. Offline files use `OFFLINE_DAYS=36500`, capped at `valid_until`. Demo grants
remain at most 30 days. Integer timestamps beyond 2^32 seconds are supported.
Undated paid clients skip clock-guard arithmetic and the untrusted-state check, but
still refuse when the plain PC clock reaches the lease's own signed `expires`.
Server-issued 100-year grants tolerate a clock set back 20 years or forward 10 years;
legacy 30-day leases and 365-day offline files retain their signed expiry. Demos and
paid keys with `validUntil` keep the full clock guard. PC identity, signature, status,
integrity, terms and updates entitlement remain enforced.

Remote paid moves have been removed. `move:true` returns `release_first` (409)
without changing seats. The old PC must release online first, or the owner resets
it. Release still counts against the existing allowance and clears local rights.
Owner changes reach a PC through silent, opportunistic signed renewals; network,
server, verification and persistence failures retain cached rights with backoff.
Inactive paid seats receive signed cancellation rather than an unsigned error.
The signing snapshot also checks that the seat remains active, covering a reset race.

Imported offline files can authenticate optional renewal/release using the signed
lease envelope instead of a saved activation key. The server verifies before parsing,
requires paid/offline claims and matches key/PC identity to the database and request
fingerprint. Verification uses only the non-secret `LEASE_VERIFY_KEYS` public-key map;
signing continues to use `SIGNING_KEYS`. Retired private keys never need to remain
online: retaining their public keys keeps old offline files verifiable after rotation.
Production includes both licence public keys from `src/licensing/keys.py` and rejects
TEST kids even if a verification key was cached in another environment. The local
deployment checker validates JSON shape, 32-byte public keys, active-kid coverage,
absence of production TEST kids and exact agreement with the app public keys. Cached grants
can be copied or replayed on their matching offline PC; immediate revocation cannot
be promised. This is a commercial decision, not a claim of online enforcement.

Reviewed builder commit `4e069e6` against `phase1_server.md`, the launch rules, Launch Plan sections
1-5 and 8, every file in `src/`, both contract fixtures, every original test, the initial migration,
`licensing/CONTRACT.md` and `licensing/schema/telemetry.v1.json`. Work stayed in the `launch` worktree,
inside `licensing/` and `tests/`. No commit, deployment, login, production-key handling or changes to
`OMR_launch_p0`. All generated application data was synthetic.

The original 41 Worker tests passed in 2.95 s. The first attack run added 90 cases: 75 passed and
15 failed. Failures included unknown-install telemetry, missing telemetry/deactivation limits,
prototype-name schema bypasses, stream draining, invalid `move` types and reflected secret text.
Two failures were test assumptions, corrected before implementation: a literal `_` legitimately
matched `DROP TABLE` text, and Cloudflare prohibits reading its `_cf_METADATA` table.

## Results

| Gate | Result |
| --- | --- |
| Worker `npm test` | 389 passed across 6 files in 14.82 s; workerd with local D1 |
| `npm run typecheck` | Passed; TypeScript strict mode |
| Python contract | 4 passed in 0.06 s |
| Full Python suite | 946 passed, 1 skipped, 2 xfailed; 949 collected; 178.85 s |
| `git diff --check` | Passed |
| Local dev smoke | Both migrations applied to isolated local D1; demo creation 201, activation 200; server stopped |

Added **348 Worker cases** and **3 Python cases**. Final Worker counts by file: public 22, admin 10,
contract 4, auth 189, security 123 and admin-security 41. The final test command included the default
and JSON reporters to record expanded parameterized names; its temporary JSON output was removed
after producing `SECURITY_TESTS.md`. The schema, original fixtures and pinned dependencies were not
changed. Apply `0002_seat_installs.sql` before running the updated server.

Python commands used `C:\Users\Siddh\.conda\envs\omr\python.exe`:

```text
python.exe -m pytest tests/test_licensing_contract.py -q -o addopts=''
python.exe -m pytest -q -o addopts=''
```

`-o addopts=''` removes the repository's extra quiet/capture flags so the final counts and timing are
visible. No package was installed. Versions remained exactly pinned: Node 24.11.0, npm 11.6.1,
`@cloudflare/vitest-pool-workers` 0.22.0, `@cloudflare/workers-types` 5.20260924.1,
TypeScript 7.0.2, Vitest 4.1.11 and Wrangler 4.138.0. Their compatibility was exercised locally;
release age/current-stable eligibility was not re-verified against an online registry.

The first Wrangler migration invocation printed an available-update notice. Wrangler's source shows
that its banner can check npm independently of metrics; that result may have come from its cache.
Subsequent CLI calls disabled the banner, metrics and error reporting. The smoke used ports 18787 and
18789, TEST signing material from the existing fixture, an isolated `.wrangler/security-review_TEST`
database and a development admin bypass. An initial CLI attempt lost JSON quotes through Windows
argument handling and correctly returned `server_error`; escaping the argument fixed the smoke setup.
No production configuration or private key was used.

## Bugs and security holes

All implementation findings below are fixed. Design findings are separately listed below and retain
the specified behavior.

| ID | Severity | Finding and proof | Fix |
| --- | --- | --- | --- |
| B01 | high | `constructor`, `__proto__`, `toString`, `hasOwnProperty` bypassed `additionalProperties:false` because validation used `in`. Attack tests inserted path text at the root and four nested object levels. | Own-property checks for allowed and required fields; unknown property values never stored. |
| B02 | medium | A licence key used as an unknown report property name was reflected in the error's `field`. The attack response contained the key. Unexpected exception objects could also disclose request/binding values through logs. | Errors identify the containing `additionalProperties` rule; unexpected logs contain only a fixed message. A injected-error spy checks both licence text and IP suppression. |
| B03 | high | Made-up UUIDs created telemetry and unbounded installation-specific rate rows. The baseline accepted and stored an unissued install. | Only current/former seat installs qualify; unknown installs return accepted 0. A 200/day/IP guard runs before installation-specific limiting. A history table preserves eligibility across reinstall/deactivation. |
| B04 | medium | Deactivation had no rate guard. Preloaded 10/day/key and 30/day/IP counters did not stop it. | Both limits are wired before key/seat mutation and tested at their boundaries. |
| B05 | medium | Rotated Access `kid`s were rejected until the one-hour cache expired. Invalid JWKS JSON escaped as an internal error. Repeated failed loads could fetch repeatedly. | One forced cached-kid-miss refresh per minute per team domain/isolate; concurrent fetch coalescing; cooldown on failed cold, forced and normal-expiry loads; malformed JWKS returns 401. |
| B06 | high | PC creation was a read followed by unconditional insert; simultaneous activations could create duplicate identities and bypass one-demo history. Demo eligibility and initialization were separate from seat acquisition. | Conditional PC creation rechecks the same matching rule in SQLite. A seat batch rechecks PC demo history and commits seat, activation event, demo start/budget and `demo_used` together. Deterministic stale-read barriers plus ordinary races verify one winner. |
| B07 | high | Move budgets and victims were read before an unconditional batch. Two stale readers could each move the same seat, exceed quota and insert multiple active seats. | Budget/victim selection and seat transfer are guarded inside one D1 transaction. Deliberately stale budget reads and ordinary concurrent moves leave one winner, one move event and one active seat. |
| B08 | medium | Deactivation read both seat and move budget before unconditional writes. Duplicate calls could double-count one deactivation; different PCs could exceed the final annual move allowance. | Conditional deactivation rechecks active state and annual budget in the mutation; event insertion depends on that mutation. Tests force stale reads for two PCs and duplicate requests for one PC. |
| B09 | medium | A key could be paused/revoked, or its seat removed, after ticket validation and before deduction; the spending SQL checked only balance. | Atomic spending rechecks type, status, validity, demo end and active seat. A D1 test seam changes each state immediately before the real batch; no new ticket or credit deduction occurs. |
| B10 | medium | Concurrent sparse PC updates used stale stored parts and could erase a newly learned part. | Incoming nonempty parts merge with current database values in the update; `RETURNING` reads the result. A forced concurrent renewal test retains both newly learned parts. |
| B11 | medium | Chunked/streamed oversize requests were completely buffered before 413. Bodyless admin actions skipped the limit and JSON parser entirely. | Incremental bounded reads cancel as soon as the limit is exceeded. Admin writes validate/cache JSON even on actions without fields. Tests cover 16/64 KiB streams and all six such admin action families. |
| B12 | low | Invalid `move`, demo seat/move/offline options and `resetMoves` could be silently ignored due to boolean comparison/short-circuiting. Fractional/NaN/Infinity pagination could reach SQLite and cause 500. Long searches were silently truncated. | Validate supplied values before overriding demo invariants; bounded integer query parsing; reject long searches and invalid filters with 400. |
| B13 | low | JWT header/claim JSON could be null or another non-object and cause 500. | Require JSON objects, reject oversized assertions and return 401 for malformed tokens. RSA signature, `none` and public-key-as-HMAC attacks remain refused. |
| B15 | medium | CSV quoting did not prevent spreadsheet formulas in public request or customer fields. | Prefix formula-leading string fields, including leading whitespace/control characters, with an apostrophe. JSON values are unchanged. |
| B16 | low | Key creation audits omitted the actual customer/settings changes. | Audit parsed settings and generated public IDs together with the inserts. A failed-audit trigger proves an admin patch rolls back. |
| B17 | low | Overview's `today` meant rolling 24 hours; `activeDemos` counted expired/exhausted demos. | UTC calendar-day boundary and live-demo time/balance predicates, tested independently. |
| B18 | low | New PC template keys used unpadded base64url rather than the specified base64. | New keys use standard padded base64; existing per-PC keys are never changed. |
| B19 | low | Identical/replayed seals updated seat freshness inconsistently; the race-loser success path skipped PC learning. | All successful seal paths learn parts and refresh current seats while returning the stored identical envelope. |
| B20 | low | Cron retained a rate row exactly at its expiry instant. | Delete `expires_at <= now`; boundary tests retain exactly-37-day tickets and exactly-400-day telemetry. |
| B21 | low | Fingerprint candidate SQL did not imply the partial indexes' `<>''` predicate, causing scans despite the required indexes existing. | Explicit nonempty predicates; `EXPLAIN QUERY PLAN` for the actual captured lookup uses all four indexes. Conditional PC creation uses the same indexed candidate filter. |

No signature forgery, RS256/HS256 confusion or double-refund defect was found in the original core.
These are now tested more thoroughly. The original ticket balance and seal-once batches survived
concurrent requests; tests now also assert stored counts, identity failures, contradictory seals and
exact refund bounds.

## Brief verification, item by item

`Pass` means checked against source and/or a named test family, not a claim about deployment. B-numbers
identify fixed mismatches above. D-numbers identify unchanged ambiguities/design limitations.

| Brief | Rule checked | Outcome |
| --- | --- | --- |
| 0 | Worker name/main, D1 binding, placeholder database ID, daily cron, test/dev environments | Pass; `wrangler.toml` default is production and an explicit test checks it |
| 0 | Exact dependency pins, lock file, no runtime dependencies, Web Crypto primitives | Pass locally; registry release-age/current-stable assertion unverified offline |
| 0 | README test/dev/config/owner deployment instructions; no deployment | Pass; README now tells the owner to apply every migration |
| 1 | JSON request/response types, JSON errors/404, 16 KiB / 64 KiB limits | B11 fixed; unsupported public methods and unknown routes return JSON 404 |
| 1 | Envelope payload/sig/kid, unpadded base64url, exact UTF-8 signed bytes, aud/t/v/serverTime | Pass; deterministic original fixtures plus live signatures and both TEST keys |
| 1 | Integer UTC times and stable public error codes | Pass: see error inventory below |
| 1 | Key/install/fp types; 32 lowercase hex or empty; at least one part; VM/app/OS limits/enums | Pass; optional move type fixed B12; common-field ambiguity D03 |
| 2 | 19 cryptographic Crockford characters plus SHA-256 check character; normalization | Pass; 95 random bits, normalizer/check tests and 100 generated key checks |
| 2 | HMAC lookup, unique hash, AES-256-GCM recovery, random public key IDs | Pass; reveal verifies recovery and full-flow inspection finds no operational plain key |
| 2 | Paid/demo status, seats/moves/offline defaults, update year, lifetime/null validity, customer limits | Pass; creation/patch overrides still preserve demo invariants |
| 2 | Demo first start, explicit/default/VM total, used balance, days/end | B06 fixed; defaults and explicit VM scans checked; lower-than-used handling D04 |
| 3 | PC IDs, indexed hashed parts, persistent template key, VM/demo flags and last app/OS | B18/B21 fixed; flags, learning, stable identity and template persistence tested |
| 3 | At least 2 matching nonempty parts; all stored parts when fewer than 2; most matches then recency | Pass; one-part, two-part, clone, tie and replaced-part cases |
| 3 | Successful calls learn nonempty parts and last seen | B10/B19 fixed; renewal/seal race and repeat tests |
| 3 | Seats with install/active/timestamps, activation/deactivation/move events, 365-day move window | B06-B08 fixed; exact day-365 rollover and no-moves no-rights-mutation tests |
| 4 activate.1 | Normalize/find: key_format/key_not_found | Pass; every keyed public route checks an unissued valid key |
| 4 activate.2 | Revoked/paused/validity errors | Pass; no grant on invalid state |
| 4 activate.3 | Find/create PC; existing active seat reuses its identity | B06 fixed; same-PC concurrent demo guard; expired active-demo ordering D02 |
| 4 activate.4 | Different-demo refusal, key/PC repeat override, first-start VM/default scans, demo-ended | Pass with atomic guard; allow-demo path tested; D01/D02 |
| 4 activate.5 | Capacity, no_seats extras, LRU move, move quota/no_moves_left | B07 fixed; multi-seat LRU identity/event asserted |
| 4 activate.6 | Signed lease | Pass; full lease-field checklist below |
| 4 renew | Active seat required; paused/revoked signed status; expiry/not-found | Pass; authenticated status leases and not-activated behavior |
| 4 deactivate | Paid only; seat released and move counted; no moves leaves rights unchanged | B04/B08 fixed; rate rows intentionally still count failed attempts |
| 4 ticket | Active demo/PC/seat; day limit; count bounds/max; all-or-nothing spend/no_scans_left extras | Pass plus B09; two overspending requests leave exactly one ticket and 60 used scans |
| 4 ticket | Ticket ID/run/key/PC/grant/time/6h expiry/scansLeft/demoEndsAt, stored unsealed row | Pass; decoded ticket and database assertions |
| 4 seal | Ticket exists and belongs to key/PC/run; used <= granted; lowercase digest | Pass; wrong key/PC/run, unknown ticket and invalid bounds leave budget untouched |
| 4 seal | Refund once atomically, identical bytes, mismatch, expiry+30-day boundary, signed fields | Pass; simultaneous identical/contradictory seals and changed digest tests; B19 |
| 4 telemetry | Full closed schema, <=31, last-40-day valid dates, bounded numbers/strings, atomic rejection/upsert | B01/B02/B03 fixed; schema walk tests every property/$ref/container; D05/D08 |
| 4 telemetry | Install/day/key identity and country/region from request.cf | Pass; seat history lookup and existing Cloudflare-derived bounded fields; no IP collection |
| 4 offline | Paid and allow_offline, nonce/app/fp/install, seat consumed, no move, earlier expiry bound, site CORS | Pass; paid-only, disabled rights, seat-full and expiry tests |
| 5 | Lease identity t/v/aud/kid/keyId/type/licensee<=80/pcId/install/fp | Pass; recorded parts, stable IDs and school/name preference |
| 5 | issued/expires/validUntil/updatesUntil/seats/offline/status/serverTime | Pass; normal, demo and offline clipping; nullable/lifetime defaults |
| 5 | Paid features true/true/false/true; demo false/false/true/true | Pass; exact feature objects asserted |
| 5 | Demo null for paid; otherwise startedAt/endsAt/scansTotal/scansLeft/vm | Pass; full VM and explicit-scan demo objects asserted |
| 5 | templateKey and blockedVersions | Pass; bytes/base64, same PC through conversion/replacement, release policy inclusion |
| 6 | Active Ed25519 key from secret map, isolate import cache, rotation by kid | Pass; both fixture public keys and wrong-key/signature/payload attacks |
| 6 | TEST-only fixture names, fixed deterministic envelopes, Python cross-language/tamper check | Pass; no new signing fixtures or production keys; three Python rotation cases added |
| 7 auth | ADMIN_HOST, RS256 JWKS signature, matching aud/iss, expiry, admin email | Pass for every listed route; B05/B13; algorithm-none and public-key-HMAC attacks denied |
| 7 auth | Read-only common_name limited to GET overview/export; no production bypass | Pass for every route; production X-Dev-Admin ignored |
| 7 overview | Key type/status, active seats/demos, scans today/7/30, activations 7/30, new requests | B17 fixed; remaining count shapes inspected |
| 7 keys GET | q on customer/notes/id, type/status, limit/offset; parameterized filters | Pass; B12; malicious/wildcard/Unicode q tested |
| 7 keys POST | Count 1..10000, all options, plain keys/CSV returned only on authorized creation | Pass; 10000 unique IDs/plain keys/hashes/rows, one audit; B16 |
| 7 keys detail | Safe key row, seats with PC metadata, tickets and events | Pass; encrypted/hash fields excluded |
| 7 reveal | Authorized plain-key recovery and audit | Pass; audited before recovery response |
| 7 patch | status/seats/moves/reset/dates/demo totals/days/offline/repeat/customer/notes | Pass; B12; audit atomicity tested; D04/D07 |
| 7 convert | Demo to paid, same key/PC/seats, date options | Pass; full post-conversion lease identity; pending tickets D06 |
| 7 replace | New key, same settings, old revoked, seats transferred, audited | Pass for stated fields/seats; quota and pending-ticket lineage D06 |
| 7 seat deactivate | Admin action consumes no customer move, recorded/audited | Pass; zero-move key case |
| 7 PC GET/allow-demo | Safe PC detail and repeat-demo allowance/audit | Pass; no template key in detail/export |
| 7 usage | Daily installs/sheets/versions/OS/errors from telemetry | Pass; reporting tests and schema-limited counters |
| 7 releases GET/PUT | Allowed/blocked version policy and audit | Pass; signed lease includes blocked list |
| 7 audit GET | Paging with actor/action/target/at/changed fields | Pass; B12/B16; all write families represented |
| 7 export GET | Five allowlisted tables, JSON/CSV, no operational plain/hash/encrypted keys or template keys | Pass across all 10 combinations after full flow; B15; deliberate text-injection caveat D08 |
| 7 audit rule | Every successful write/reveal, who/what/id/when/changes; no generated plain key | Pass; creation details fixed B16, failed-audit transaction rollback tested |
| 8 rates | Activate 20/h/IP +50/d/key; renew 30/d/install; ticket 600/h/key; seal 1200/h/key | Pass; endpoint wiring plus fixed-window boundary assertions |
| 8 rates | Telemetry 20/d/install; offline 20/d/IP; free-demo start 10/d/IP; 429/retryAfter | Pass plus requested telemetry 200/d/IP and deactivate 10/d/key +30/d/IP |
| 8 privacy | HMAC-only rate subjects, no raw operational IP; expires after two days | Pass; all application tables after full synthetic flow inspected |
| 8 CORS | Only two website paths; configured origin; OPTIONS; no CORS on other public routes | Pass; nonwebsite preflights/methods and wrong origins refused |
| 8 cron | Expired rates, unsealed tickets older than 37d without refund, telemetry older than 400d | B20 fixed; boundary/sealed-retention/counter preservation assertions |
| 9 config | All specified vars/defaults and three secrets; test/dev clock only; production rejects test-* kid | Pass; all six signing routes refuse before mutation, real signed production-clock check |
| 10 database | All named tables, CHECK constraints and specified indexes; atomic D1 batches | Pass; original migration preserved; additive history migration; B06-B10/B14/B21 |
| 11 suite | Original cases, independent attacks, offline workerd/local D1, under-minute target | Pass; expanded test inventory linked below; elapsed Worker suite well under 60 s |
| 11 smoke | Local Wrangler dev, TEST admin-created demo, activation, shutdown | Pass; isolated persistence and explicit free ports; no production resources |
| 12 scope | Ignore node_modules/.wrangler; only licensing/tests changes, no Python app changes | Pass; existing ignores retained; only Python contract test changed |

Public error inventory: `bad_request` 400, `key_format` 400, `key_not_found` 404,
`key_paused`/`key_revoked`/`key_expired` 403, `no_seats` 409 (seats/movesLeft), `no_moves_left` 409,
`not_activated` 409, `not_allowed` 403 for public rights, `demo_used_on_pc`/`demo_ended` 403,
`no_scans_left` 409 (scansLeft), `count_too_large` 400, `ticket_not_found` 404,
`ticket_mismatch`/`seal_mismatch` 409, `rate_limited` 429 (positive integer retryAfter),
`payload_too_large` 413 and `server_error` 500. Admin/unknown-route errors additionally use
`unauthorized` 401, `forbidden` 403 and `not_found` 404. Messages are fixed plain English.

SQL audit: searched every `prepare`, interpolation and `bind` in `src/`. The dynamic SQL consists
only of fixed fingerprint columns, fixed update column names, allowlisted predicates and internal
conditional fragments. All incoming keys, IDs, fingerprints, free text, q, pagination, JSON record
arrays and timestamps are bound parameters. No attacker-controlled string is inserted as SQL code.

Privacy verification inspects every readable application table discovered through `sqlite_master`,
including rate_limits, audit, seat_events and the new seat_installs history, after activation, renewal,
ticket/seal, telemetry, deactivation, offline activation, request, reveal, replace and release policy.
The test checks displayed and normalized keys and the raw test IP; it then checks every export format
and table. Cloudflare's reserved `_cf_*` tables are not readable through D1 and are excluded. This
proves the exercised data paths, not a universal guarantee against deliberately encoded text (D08).

## Coverage of section 11 and additional attacks

Original strong cases retained: key normalization/check character; basic activation; one-part and
clone matching; full seats; basic move/deactivate; key state/renewal; VM first demo; allow-demo;
ticket overspending; basic refund/idempotent seal; offline/CORS/honeypot; original contract bytes.

Weak or missing cases were supplemented as follows:

| Section 11 topic | Added or strengthened assertion |
| --- | --- |
| Matching/placeholders/learning | Opaque 0/f hashes vs empty rejection; exact two matches; tie scoring/recency; concurrent sparse learning; actual index plan |
| Seats/moves/deactivate | Last-seat race paid/demo; forced stale budgets; same-PC duplicates; multi-seat LRU; day-365 boundary; no-rights-mutation on failure |
| Demo first activation/farming | VM with explicit budget; VM on previously physical PC; two demo keys racing one new PC; exact-two match vs guid-only clone |
| Demo endings/tickets | Exact last day for activation/ticket; invalid counts; pause/revoke at request and during batch; unavailable seat at spend; below-used admin refusal |
| Seals | Concurrent identical and contradictory seals; invalid used types/ranges; another key/run/PC; missing ID; changed digest; late boundary; stored counter and bytes |
| Telemetry | Full schema walk including every ref and container; inherited-name bypasses; all-or-nothing validation/upsert; historical installs; per-IP flood; unknown-install silence |
| Offline | Seat consumed; full-key refusal; allow_offline false; 365-day and validUntil clipping |
| Rate limits | All endpoint guard wiring plus each exact fixed-window retry/reset, including new guards |
| Admin auth | Every listed route crossed with missing/expired/wrong-aud/wrong-iss/none/public-key-HS256/non-admin/wrong-host; service principal on every route; malformed JWT/JWKS; rotation/cooldowns |
| Bulk/reveal/convert/replace | 10000 unique keys/IDs/hashes/rows and one audit; every write family; failed-audit rollback; stable PC/template/key identity and transferred seats |
| Exports/privacy | All five tables in both formats; all application tables inspected; no error/log echo; CSV formulas neutralized |
| Production/signatures | Top-level environment; real-clock signed lease; all signing routes reject test kids before writes; b kid selects only b public key; modified signature and payload fail; Python rotation cases |
| Body/protocol | Early streamed 16/64 KiB cancellation; all bodyless admin write families; invalid JSON/types/Unicode/long strings; constrained/permitted SQL text; nonwebsite OPTIONS and unknown methods/routes |
| Cron | Exact expiry/age boundaries; sealed ticket retained; discarded unsealed ticket does not refund |

The complete added-case names and counts are in [SECURITY_TESTS.md](SECURITY_TESTS.md). Existing
`admin.test.ts` bulk generation and `public.test.ts` telemetry cases were strengthened without
increasing their counts. Concurrency tests include explicit D1 read barriers because an ordinary
`Promise.all` alone can accidentally serialize and miss the original races.

## Design questions for Claude (behavior unchanged)

| ID | Severity/impact | Question and current behavior |
| --- | --- | --- |
| D01 | high, design | Fingerprints, VM status, `used` and digest are client assertions. A patched client can invent a new PC/claim non-VM or underreport actual work. The server cannot attest physical hardware or consumed scans from this contract. Should a later phase add stronger possession/attestation/reconciliation? No undocumented attestation policy was added. |
| D02 | medium, brief ordering | Activate step 3 says an existing active seat immediately gets a lease; step 4 says an ended demo is refused. Code checks demo end even for an existing seat; renew can return an active-status lease with ended time/zero scans. Retained the safer activation refusal and documented/tested it rather than granting around the demo gate. Which ordering/status does the client need? |
| D03 | low, input contract | Section 1 calls vm/app common fields for activate/renew/deactivate/ticket/seal, while the detailed endpoint schemas omit them from the last three. Code follows the detailed endpoint shapes and requires vm/app/os only for activate/renew. Which wording should the contract ultimately use? |
| D04 | medium, credit policy | Brief permits admin-changing total without specifying below-used behavior. Current patch rejects total < used, and D1 enforces used <= total; nothing changes. Should reductions instead preserve debt/clamp remaining scans/end the demo? That requires an explicit policy and schema decision. |
| D05 | medium, telemetry trust | Eligibility proves only that an install UUID held a seat, not that the sender owns it. A known UUID can submit fabricated usage within the new limits. Is a lease-bound credential required later? Validation remains before the unknown-install drop, so malformed reports still return bad_request. |
| D06 | medium, key lineage | Replacement transfers seats/settings but leaves move events and issued tickets on the old key; the new key consequently starts with a fresh move window, and old-demo ticket refunds affect the old copied balance. Conversion clears demo accounting and makes old ticket sealing not_allowed. Should move/ticket/refund lineage survive replacement/conversion? Moving signed IDs blindly would break issued envelopes; behavior retained. |
| D07 | low, admin semantics | resetMoves deletes historical move/deactivation events, changing historical reporting; PATCH customer treats the provided object as a replacement, clearing omitted fields. Should reset use a counting cutoff and should nested PATCH be sparse? The brief does not specify these semantics, so they remain unchanged. |
| D08 | medium, privacy wording | Free text in customer/notes/request fields and descriptive allowlisted telemetry strings can deliberately encode a licence key, IP or name. Absolute claims that *no such bytes ever appear anywhere* are incompatible with those allowed fields. Operational key/IP collection is suppressed and tested; should fields or the privacy guarantee be narrowed? Opaque valid fp hashes, including all-0/all-f-looking hashes, also cannot identify raw SMBIOS placeholders; dropping raw placeholders is the client's job. |
| D09 | low, configuration/hosting | Numeric vars are trusted configuration, and test-key refusal is based on kid prefix, not private-key identity. Decide deployment validation and real Cloudflare CPU/memory budgets in phase 8; local workerd has no production billing/CPU enforcement. No real production key/config was accessed. |

Other unchanged qualifications: returning plain keys on authorized creation/reveal/replace/approval
(including creation CSV) is explicitly required; the no-plain-key export rule applies to
`/admin/api/export`. Forty-day telemetry eligibility currently includes the boundary day. Access
refresh throttling is per team domain/cache/isolate, not a distributed global limiter. The broad
privacy guarantee also depends on Cloudflare's own infrastructure, beyond readable application D1.

## File-by-file changes

| File | Change |
| --- | --- |
| src/auth.ts | Rotation refresh/cooldown/coalescing, malformed JWT/JWKS handling and bounded token size |
| src/db.ts | Indexed conditional PC creation, atomic seat/demo/move/deactivate operations, merged PC learning, exact rate cleanup |
| src/public.ts | Deactivate/telemetry guards, seat-history eligibility, ticket state recheck and successful-seal freshness |
| src/http.ts | Bounded cancellable streamed JSON, parsed-body cache and private-value-free error logging |
| src/index.ts | Admin auth precedes body checks; unknown public routes/methods return 404 consistently |
| src/admin.ts | Input/query validation, complete creation audit, guarded decisions, school bridge, safe CSV and corrected overview |
| src/crypto.ts | Standard padded base64 for newly created PC template keys |
| src/telemetry.ts | Own-property allow-list validation and nonreflective unknown-field paths |
| migrations/0002_seat_installs.sql | Add/backfill seat-install history; insert/update triggers retain reinstall identities atomically |
| test/security.test.ts | Public protocol, money, concurrency, telemetry, rate, privacy, production and rotation attack cases |
| test/admin-security.test.ts | Config, admin input/audit/decision/reporting/export/body-limit regressions |
| test/auth.test.ts | Every-route adversarial matrix, service-principal matrix, JWKS rotation/failure and malformed JWT cases |
| test/admin.test.ts | Strengthen 10000-key uniqueness/storage/audit assertions |
| test/public.test.ts | Exercise valid telemetry from an actual activated install |
| test/helpers.ts | Clear the new history table between cases |
| test/raw.d.ts | Type the raw Wrangler config import used by its configuration test |
| tests/test_licensing_contract.py | Add three TEST-b cross-language key-selection/signature-forgery cases |
| licensing/CONTRACT.md | Document added limits, telemetry history, body/error safety and bounded admin behavior |
| README.md | Apply both migrations, explain new guards and disable CLI update/telemetry side effects |
| SECURITY_REVIEW.md / SECURITY_TESTS.md | Independent review, exact verification results and expanded added-test names |

The original migration, dependency files, signing fixtures and app code are untouched. The additive
migration must be applied before running this version against an existing local or future deployed
database. Production CPU limits, Access behavior on the real host and real-PC client enforcement
remain phase-8/client gates, not claims made by this offline test run.

## Self-serve free demo review

`/v1/demo/start` validates the common online fields without a key and requires
terms before mutation. It resumes only an active, unexpired, unexhausted demo
seat. New keys and seats are created in a serialized D1 transaction, rechecking
PC eligibility and the rolling global cap in SQL. Failure rolls back insertion;
a racing start resumes its winner. Owner one-time allowances are consumed in
the same batch, including owner-issued non-repeat key activation.

Abuse limits: one demo per PC using existing fingerprint matching and
`pcs.demo_used`, 10 start calls/network/day (including resumes), and
`DEMO_STARTS_PER_DAY` (default 300) new app keys in 86,400 seconds. Owner keys and
resumes bypass only the global new-key count. VMs retain the smaller 1,000-scan
allowance; normal PCs get 10,000, both seven days. Batch tickets and marked outputs
are unchanged. A person faking hardware IDs can appear as another PC and obtain
another demo; network/global caps bound that known limitation. No raw IP is kept
in counters: existing HMAC hashing, two-day expiry and daily cleanup remain.

The request-form routes, owner request queue and request export were removed.
Offline activation keeps its website-origin checks and preflight security tests.
Tests cover same-PC races, cap races and transactional rollback locally only.
