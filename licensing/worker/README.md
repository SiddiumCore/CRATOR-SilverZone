# CRATOR licence Worker

This directory contains the Cloudflare Worker and the owner's licence desk. It signs CRATOR leases and demo
tickets, stores licence state in D1, accepts allow-listed daily telemetry, and exposes a Cloudflare
Access-protected admin panel and JSON API. Nothing here deploys automatically.

Paid licences work offline permanently after one activation (including QR/file activation).
`PAID_LEASE_DAYS` and `OFFLINE_DAYS` default to `36500`; online dated paid keys expire
at `valid_until`, and offline files never exceed that date. Demo leases keep `LEASE_DAYS=30`.
Remote `move:true` activation returns `release_first` (409); release on the old PC first,
or ask the owner to reset the PC. The release allowance remains two per rolling year.
Paid background checks are optional, silent and preserve cached rights on failure.
Offline files can authenticate renewal/release with their signed envelope instead of a key.

Revoked/refunded/moved licences keep working on a PC that never goes online again.
Paused and reset licences have the same limitation. The owner accepted this on
**13 October 2026** for an internet-free product. Admin confirmations state this plainly.
Only signed renewal status can cancel cached rights; inactive paid seats receive
signed `revoked` for that PC. Retired private signing keys never need to stay online;
keep their public keys in `LEASE_VERIFY_KEYS` so old offline files remain verifiable.
Undated paid grants skip clock-guard and untrusted-state checks but still expire when
the plain PC clock reaches their signed `expires`. Legacy short grants keep that expiry.
See [the contract](../CONTRACT.md) for the exact inputs and lifetime rules.

## Test

Node 24 is recommended. Tests run offline in `workerd` with a local D1 database:

```text
npm ci
npm test
npm run typecheck
```

`npm test` runs the Worker cases plus the Node deployment-check and Sheet-sync cases. The tests
use only synthetic data and stub Google services; they never call Google or Cloudflare's API.

The test Ed25519 keys are public fixtures under `../../tests/fixtures/licensing/`. Never use them in
production.

## Run locally

Create an ignored `.dev.vars.dev` file containing development-only values:

```text
SIGNING_KEYS={"test-2026a":"<private_pkcs8_b64 from the TEST fixture>"}
KEY_PEPPER=<random development-only text>
KEY_ENC_KEY=<base64 of exactly 32 random development-only bytes>
```

Then initialise the local database and start Wrangler (port 5757 must not be used):

```text
$env:WRANGLER_SEND_METRICS="false"
$env:WRANGLER_HIDE_BANNER="true"
$env:WRANGLER_SEND_ERROR_REPORTS="false"
npx wrangler d1 migrations apply crator-licence-dev --env dev --local
npx wrangler dev --env dev --port 18792 --local
```

In `dev` and `test` only, an admin request may use `X-Dev-Admin: owner@dev.invalid`. Production
ignores that header. `X-Test-Now` similarly overrides the clock only in `dev` and `test`.
`WRANGLER_HIDE_BANNER` also prevents the banner's npm update check during offline testing.

Apply all four migrations. `0002_seat_installs.sql` remembers installations that have held seats,
including previous install IDs after a reinstall. Telemetry silently discards unknown installations
and limits each IP to 200 requests a day. Customer deactivation is limited to 10/day/key and
30/day/IP. See the contract for all limits and [the security review](SECURITY_REVIEW.md) for the
independent test results.

`0003_moves_reset.sql` adds a reset date instead of deleting PC history. A move counts only strictly
after the later of that date and 365 days ago, including signed counters and transactional budget
checks. Customer PATCH merges fields; an empty string clears a field and unchanged values stay out
of the audit changes.

`0004_acceptances.sql` records explicit versioned institution agreement on
successful online/offline activation and on renewal when supplied. The wire
field stays optional for old clients. Detail shows per-PC missing records and
bounded history; Export offers acceptance JSON/CSV. Python and Worker validate
the same maximal fixture in `tests/fixtures/licensing/telemetry_full_TEST.json`.

For the panel, open `http://localhost:18792/` with the dev bypass supplied as an extra HTTP header
(the browser walkthrough does this). It is not a login screen. Production requires Cloudflare Access.
The public host serves no panel files. `[assets]` points to `admin-ui/`, with `run_worker_first=true`,
so every asset is authenticated before delivery. All panel responses, including errors, carry the
strict CSP, no-store, nosniff and no-referrer headers. The UI has no build step or runtime dependency.
Full keys stay in memory and are cleared after ten minutes or navigation; downloads and copied text
are deliberately controlled by the owner. The new `/admin/api/settings` route supplies the download
link and demo defaults and is restricted to owner principals.

Browser walkthrough (start the local server first, then stop it afterwards):

```text
<Playwright Python> test/browser_check.py --output <scratchpad/codex/p7b_check/fix>
```

To isolate synthetic test state, add `--persist-to .wrangler/p7b_TEST` to both the migration and dev
commands. The walkthrough creates demo/full keys in batches of 1 and 500 plus a 1,000-key batch, exercises the actions,
checks the first-error stop with 300 successful keys,
checks every export, and saves screenshots in both themes at desktop and phone sizes.
See [the Sheet setup](../sheets/README.md) for the owner's mirror.

## CPU budget

Workers Free allows 10 ms of CPU per HTTP request and cron run. D1 waits do not count toward that
budget. Bounds below limit Worker work, independently of the number of stored schools or reports.
Database scans, joins, counts, grouping, fingerprint ranking and cleanup stay in SQL. These bounds
are design controls; local testing cannot certify Cloudflare CPU usage.

| Route | Bound on Worker work per request |
| --- | --- |
| `GET /admin/api/overview` | SQL aggregates only: at most 6 key groups, 4 scalar rows and 3 scan windows. SQL takes the max of tickets/reports per key/day. |
| `GET /admin/api/settings` | One fixed settings object. |
| `GET /admin/api/keys` | Default 100, maximum 1,000 rows; `limit`/`offset`. Move-window cutoff is bound. |
| `POST /admin/api/keys` | Maximum **100** keys; one SHA-256, HMAC and AES operation per key; cached key imports warmed once, 2 D1 batch statements. |
| `GET /admin/api/keys/:id` | One key; seats/acceptances default 100, max 1,000 (+1 lookahead); indexed latest consent per seat; latest 50 tickets, 100 events and 100 audits. |
| `PATCH /admin/api/keys/:id` | Fixed editable fields; same bounded detail response. |
| `POST /admin/api/keys/:id/convert` | One key update/audit; same bounded detail response. |
| `POST /admin/api/keys/:id/reveal` | One key read/decrypt and one audit. |
| `POST /admin/api/keys/:id/replace` | One new key; seat transfer happens in SQL, no per-seat Worker loop. |
| `POST /admin/api/keys/:id/seats/:pc/deactivate` | One seat; move counts and updates in SQL. |
| `GET /admin/api/pcs/:id` | One PC; seat history default 100, max 1,000 (+1 lookahead), `limit`/`offset`. |
| `POST /admin/api/pcs/:id/allow-demo` | One PC lookup/update and audit. |
| `GET /admin/api/usage` | 1-400 UTC days; all counters/JSON arrays grouped in D1. At most 400 daily JSON strings, passed through without parsing reports. |
| `GET /admin/api/releases` | Default 100, max 1,000 (+1 lookahead), `limit`/`offset`. |
| `PUT /admin/api/releases` | One policy update/audit; at most 100 blocked versions, enforced atomically in SQL. |
| `GET /admin/api/audit` | Default 100, max 1,000 rows; `limit`/`offset`; no parsing changes in Worker. |
| `GET /admin/api/export` | Default 500, max 1,000 (+1 lookahead); usage is at most 30 SQL-aggregated days. No plain keys/template keys. |
| `POST /v1/activate` | One matched PC selected/ranked in SQL (`LIMIT 1`); SQL seat/release counts; one lease signature with at most 100 blocked versions; fixed consent validation and at most one insert. |
| `POST /v1/renew` | One matched PC/seat/key; one lease signature with at most 100 blocked versions; fixed consent validation and at most one insert. |
| `POST /v1/offline/activate` | One matched PC selected in SQL; one seat and one lease signature, at most 100 blocked versions; fixed consent validation and at most one insert. |
| `POST /v1/deactivate` | One PC/seat/key; move count and eligibility in SQL. |
| `POST /v1/demo/ticket` | One ticket reservation and signature; scan count 1-100,000, no loop over scans. |
| `POST /v1/demo/seal` | One ticket receipt/signature (or stored receipt), no loop over scans. |
| `POST /v1/demo/start` | Required terms, one atomic key/seat start or existing-demo resume; 10/day/IP and global cap. |
| `POST /v1/telemetry` | At most 31 reports and **64 KiB total body**; schema field lists/regexes compiled once; one SQL `json_each` upsert. |
| Admin assets / public `OPTIONS` | One authenticated ASSETS fetch or fixed CORS response; no database row iteration. |
| Scheduled cleanup | Exactly 3 SQL DELETE statements; no rows loaded or parsed in Worker, regardless of cleanup backlog. |

Other JSON request bodies are capped at 16 KiB. Admin authentication caps JWTs at 16 KiB and performs
one RSA verification using cached Cloudflare Access certificates (64 KiB response, at most 100 keys). Telemetry schema bounds also cap
nested arrays (100 errors, 100 crashes, 100 guide chapters, 16 screens), subject to the total body cap.
An older database containing more than 100 blocked releases fails closed when issuing a lease;
allow old versions to bring the blocked set within the cap.

The panel permits **1-10,000** keys per form submission and sends sequential requests of at most 100.
It shows `Created 300 of 1,000...`, stops on the first error, and displays/downloads every successful
key from the batch together. Requests are not automatically retried, so a lost response can leave
created keys in the database; use the audit/list before issuing another batch.

Key detail seat pagination uses `seatsLimit`/`seatsOffset` and returns `seatsNext` (integer or null).
PC history and release lists return `next` alongside their existing arrays and
`limit`/`offset`. The panel pages PC history and policies instead of hiding later rows.

### Paged exports

`GET /admin/api/export?table=keys&format=json&limit=500&offset=0` returns
`{table, rows, limit, offset, next}`. `limit` defaults to 500 and must be 1-1,000; `offset` defaults to
0 and must be a nonnegative integer. `next` is the next offset or null when complete. Ordering is
stable with a unique tie-breaker. Each page reads one extra row to determine whether another exists.

CSV pages each contain one header row. The **`X-Next-Offset` response header** supplies the next
offset only when more rows exist; its absence ends the export. A page beyond the end is empty
(`CRLF` only). Callers must keep the first header and strip subsequent headers. The panel joins all
CSV or JSON pages into one download. The Sheet fetches all pages of all four tables, then writes one
atomic batch, with one `updateCells` operation per tab. Offsets are not a database snapshot: avoid
concurrent edits during a long export/sync if a consistent point-in-time copy is needed.

### Local measurements

Measured against `wrangler dev --env dev --local --port 18792` with isolated TEST data and a fixed
clock, using a direct loopback HTTP connection with the admin Host header. Five sequential samples:

| Request | Wall time samples (ms) | Median (ms) | Body |
| --- | --- | ---: | --- |
| `POST /admin/api/keys`, 100 paid keys | 60.660, 13.188, 13.300, 13.177, 13.514 | 13.300 | 103 bytes |
| `POST /v1/telemetry`, 31 synthetic reports | 15.849, 15.750, 15.726, 16.393, 15.841 | 15.841 | 35,092 bytes |

**Local wall time is only an upper-bound hint, not Cloudflare CPU time.** It includes transport,
Wrangler and D1 waits; the dev bypass also omits Access JWT verification. No deployment or
production CPU measurement was performed. Metadata is in `scratchpad/codex/p7b_check/fix/measurements.json`.

## Configuration

`wrangler.toml` defines these string variables: `ENVIRONMENT`, `ACTIVE_KID`, `LEASE_VERIFY_KEYS`,
`LEASE_DAYS`, `PAID_LEASE_DAYS`, `OFFLINE_DAYS`, `DEMO_SCANS`, `DEMO_VM_SCANS`, `DEMO_DAYS`,
`DEMO_MAX_TICKET`, `DEFAULT_MOVES`, `ADMIN_HOST`, `SITE_ORIGIN`, `ACCESS_TEAM_DOMAIN`,
`ACCESS_AUD`, `ADMIN_EMAILS`, and
`EXPORT_CLIENT_IDS`. The D1 binding is `DB`. `ADMIN_EMAILS` and `EXPORT_CLIENT_IDS` are comma-separated.

`LEASE_VERIFY_KEYS` is a plain, non-secret JSON object mapping kid to base64 raw
32-byte Ed25519 public key. Production contains `lic-2026a` and `lic-2026b` from
`src/licensing/keys.py`; test/dev contain their TEST public keys. The deployment
checker requires the active kid, both app public keys, exact key matches, and no
`test-` kids in production. Keep retired public keys for old offline credentials.

These are secrets and must be set with Wrangler, never committed:

- `SIGNING_KEYS`: JSON mapping signing key ids to base64 PKCS#8 Ed25519 private keys.
  Only keys still used to sign need to be online; verification uses `LEASE_VERIFY_KEYS`.
- `KEY_PEPPER`: a high-entropy HMAC secret for licence lookups and rate-limit identifiers.
- `KEY_ENC_KEY`: base64 encoding of exactly 32 random bytes for AES-256-GCM key recovery.

Cloudflare Access supplies `Cf-Access-Jwt-Assertion`. Optional binding `JWKS_FETCHER` is only a test
seam for an offline fake JWKS service; production fetches the configured team-domain JWKS over HTTPS.

## Phase-8 deployment steps (do not run yet)

1. **Before any Worker is published**, protect the entire admin host with Cloudflare Access,
   require the owner's Google login, switch on Google-account 2-Step Verification, and prepare the
   read-only Sheet service token. Verify the anonymous denial before uploading code or secrets.
   [Access](https://developers.cloudflare.com/workers/configuration/cloudflare-access/) /
   [2-Step Verification](https://support.google.com/accounts/answer/185839).
2. Generate production Ed25519 signing keys and the two data-protection secrets offline; do not reuse
   the test fixtures.
3. Create the production D1 database with Wrangler, replace the placeholder `database_id`, and apply
   all files in `migrations/` in order with `--env production`.
4. Fill the real admin host, site origin, Access team domain/audience, admin emails, and export client
   ids in **[env.production.vars]** and the real D1 id in **[[env.production.d1_databases]]**.
   Production deployment uses this named environment; top-level placeholders are not its settings.
5. Upload **all three secrets in one step** with
   `npx wrangler secret bulk <private-ignored-secrets-file.json> --env production`, containing only
   `SIGNING_KEYS`, `KEY_PEPPER`, and `KEY_ENC_KEY`. Treat this as a publication step; keep the file
   outside tracked source and remove it after successful upload. Do not upload secrets one by one.
   `wrangler secret put` creates a version and **deploys immediately**.
   `wrangler versions secret put` instead creates an undeployed version for a later explicit deployment;
   it updates one named secret, so it is not the all-secrets setup command here.
   [Cloudflare secrets](https://developers.cloudflare.com/workers/configuration/secrets/).
   Both command forms were checked offline with pinned local Wrangler **4.138.0** `--help`
   on 2026-10-09. The Worker refuses every licence/admin route before database/asset access
   if any of these secrets is missing.
6. Save **only secret names**, never their values, and run the offline check. From this directory:

   ```powershell
   npx wrangler secret list --env production > secret-names.production.json
   node ../tools/check_deploy.mjs wrangler.toml secret-names.production.json
   ```

   The check refuses placeholder D1 ids, test/dev key ids and settings, invalid origins/hosts/emails,
   empty allow-lists, missing secret names, and malformed, incomplete or mismatched public-key maps.
   It uses the pinned Wrangler TOML parser installed by
   `npm ci`. It does not read `.dev.vars`, signing material, or secret values, and makes no network
   request. PowerShell 5 redirection creates UTF-16: use
   `npx wrangler secret list --env production | Out-File -Encoding utf8 secret-names.production.json`
   instead. Keep this local file untracked. Numeric ranges are:

   | Setting | Allowed range |
   | --- | --- |
   | LEASE_DAYS | 1–365 |
   | PAID_LEASE_DAYS / OFFLINE_DAYS | 1–36500 |
   | DEMO_DAYS | 1–3650 |
   | DEMO_SCANS / DEMO_VM_SCANS | 1–1,000,000,000; VM limit cannot exceed normal limit |
   | DEMO_MAX_TICKET | 1–100,000 |
   | DEFAULT_MOVES | 0–100,000 |

   This checks configuration and secret presence, not secret strength or the identity of signing
   keys. The owner must verify that production signing/public keys match and are not TEST fixtures.
7. Deploy with `npx wrangler deploy --env production`, attach both API/admin routes to this same
   Worker, and confirm the daily cron. Disable the public workers.dev URL if unused. Verify that
   anonymous panel access is refused and the Sheet token cannot access keys, assets or any write.
8. Perform the phase-8 clean-PC activation, demo ticket/seal, offline activation, and signed-update
   checks before issuing real keys.

## Self-serve free demo

Anyone can download CRATOR and press **Start free demo** after entering their
school/institution and accepting the Terms and Privacy policy. No request form,
key entry or owner approval is needed. `/v1/demo/start` returns the protected key
and signed lease; a reinstall on the same PC resumes a usable active demo.
Migration `0005_self_serve_demo.sql` adds indexed key origins (`admin`/`app`). The
panel displays origins, filters keys by origin and reports free starts over 7/30
days. Export and Google Sheets contain keys, PCs, seats and usage; terms acceptances
are also available through export. Creating, extending, converting and allowing
another owner demo remain available.

Protection: one demo per PC by fingerprint and `demo_used`; 10 start calls per
network per day, including resumes; `DEMO_STARTS_PER_DAY="300"` app-created keys
over a rolling day; VM allowance 1,000 scans versus 10,000 on a normal PC, both
seven days. Tickets count batches and outputs retain demo marks. Key/seat creation
and one-time owner allowance consumption share a D1 transaction, with rollback
and concurrency tests. Faked hardware IDs can appear as another PC; the network
and global caps bound this known limit. IPs remain HMAC counters with two-day
expiry and daily deletion of expired rows.
