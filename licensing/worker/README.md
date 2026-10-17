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

Apply all seven migrations. `0002_seat_installs.sql` remembers installations that have held seats,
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

### Cashfree shop

`0007_shop_orders.sql` is the single shop migration after `0001`–`0006`. It creates `orders`, `order_events`, `invoice_counters` and
`invoices` plus their indexes, with nullable `last_attempt`, structured invoice fields and stable
CHECK constraints. It leaves the `keys` schema and existing customer values unchanged. State/GST-code
mappings, GSTIN checksums and the taxable-value threshold are enforced by `shop-validation.ts`. Shop keys use
the existing paid defaults and `origin=admin`. Amount/currency are set by the Worker; a webhook is
only a trigger for Cashfree API verification. See [the contract](../CONTRACT.md#website-checkout).
The public website uses `/v1/shop/orders` and `/v1/shop/status`; Cashfree sends raw-body signed
notifications to `/v1/shop/cashfree`. The owner panel's **Orders** view lists payments, mismatch/partial
refund flags, last payment attempt, delivery status, event history, reconciliation, e-mail replay and invoice CSV export.
For ACTIVE orders, status polls, failed/user-dropped webhooks and owner Reconcile query Get Payments.
Failed/cancelled attempts return recoverable `unpaid` with `attempt:"failed"` or `attempt:"cancelled"`;
a retry in PENDING returns `pending`, and a later PAID order still fulfils once. Cron keeps Get Payments
for PAID verification only. Attempt queries share the provider call budget and D1 endpoint limits.

These additional secrets are optional for licensing and are checked only by shop/delivery code:

- `CASHFREE_APP_ID` and `CASHFREE_SECRET_KEY`: Cashfree PG credentials (TEST for sandbox, PROD for production).
- `RESEND_API_KEY`: delivery credential; without it paid keys still appear on the website and e-mail is `off`.

All three must be present to pass the production deployment check with `SHOP_OPEN="true"`.
They are deliberately excluded from the licensing startup secret requirement. Missing Cashfree
credentials or a closed shop returns 503 `unavailable` from the three shop routes; ordinary licensing
continues. No provider error response, raw webhook, card data, token or key enters the logs/events.

| Variable | Meaning / production default |
| --- | --- |
| `SHOP_OPEN` | `"true"` or `"false"`; production starts **false**. |
| `CASHFREE_MODE` | `sandbox` or `production`; production deployment must use `production`. |
| `CASHFREE_API_VERSION` | Pinned `2026-01-01`. |
| `SHOP_SITE_ORIGIN` | Browser CORS and return URL; `https://crator.eleway.in`. |
| `SHOP_API_ORIGIN` | Notification URL origin; `https://crator-api.eleway.in`. |
| `SHOP_PRICE_INR_PAISE` | Positive integer, `3800000` (INR 38000.00 including GST). |
| `SHOP_PRICE_USD_CENTS` | Positive integer, `49900` (USD 499.00). |
| `MAIL_FROM` | `CRATOR <licence@eleway.in>`. |
| `MAIL_REPLY_TO` | `shop.eleway@gmail.com`. |
| `MAIL_SUPPORT_URL` | `https://crator.eleway.in/contact/`. |

Origins have no trailing slash/path. Browser requests may never supply a price. API requests use
Cashfree's prescribed headers, an order-derived UUID for Create Order retries, 15-second fetch timeouts
and bounded provider response bodies (128 KiB). Per-account endpoint counters enforce the documented
Cashfree production/sandbox minute limits. Refunds are detected, never created here; refund in the
Cashfree dashboard. Successful partial refunds are added per retained payment and only the full amount
cancels the key. An extra attempt's auto-refund cannot cancel the payment retained for the licence.

The `*/15 * * * *` safety net shares a hard **two-call Cashfree/Resend budget** per invocation.
It first retries due e-mails, then checks due created orders youngest first, then checks due refunds.
Created reconciliation reserves two slots for Get Order plus possible Get Payments; with one slot
remaining it waits until another run, while refunds can use that slot. At most one created order is
selected per run. Created orders with NULL `last_checked_at` are due; otherwise the interval is
15 minutes below age 1 hour, hourly at age 1–<6 hours, and every 6 hours at age ≥6 hours.
Selection compares indexed timestamp ranges; an empty due queue makes zero external calls.
Older created orders are queried before expiry;
Get Order HTTP 404 marks a created order older than 30 minutes failed with one `create_failed`
event containing `{status:404}` in cron, polls and owner Reconcile; younger orders retry, and orders
with a key or refund are protected. Other provider failures remain for retry. Created orders with a PAID mismatch
are skipped until the owner uses **Reconcile**. The unique event index deduplicates mismatches and Create Order rejections per order,
and partial refunds per distinct refunded total. Refund checks cover payments within the last ten days,
with NULL `last_checked_at` or a check strictly older than 24 hours. Refund webhooks still act at once. E-mail claims are
atomic, recoverable after ten minutes, with five automatic attempts and 15-minute exponential backoff.
The existing `17 2 * * *` cleanup still runs its same three SQL DELETEs.

Delivery keeps a database sent flag and uses `<order id>-<attempt number>` as Resend's `Idempotency-Key`,
with the attempt number read from `email_attempts` after the atomic claim.
[Resend documents a 24-hour retention window](https://resend.com/docs/dashboard/emails/idempotency-keys).
Owner resends and retries after failure each use a new key, so both can send again within that window.
An ambiguous network failure followed by a new attempt can duplicate delivery; both contain the same licence.

Owner-supplied staging CPU measurements on **17 October 2026**: the former cron used **54 ms and 30 ms**
with about seven created orders; warm status polls (one Get Order plus D1) used **2–5 ms** and webhooks
**6–18 ms**. Workers Free allows **10 ms CPU per invocation**. The two-call schedule targets that budget;
HMAC and AES-GCM helpers cache imports by secret value per isolate, including concurrent imports and
secret changes. No new CPU measurements, provider calls or deployment were performed for this round;
there is no measured guarantee that all invocations fit 10 ms. Fetch/D1 waiting does not consume CPU.

Shop invoice data replaces the former unstructured shop billing fields. All text must already be trimmed,
exclude controls/unpaired surrogates and meet limits in Unicode characters. Unknown fields are rejected.

| Field | India with GSTIN (B2B) | India without GSTIN (B2C) | Export |
| --- | --- | --- | --- |
| `gstin` | Uppercase `^[0-9]{2}[0-9A-Z]{13}$`, valid Luhn mod 36 checksum, prefix matches state | Absent | Forbidden |
| `legalName` | Required, 2–100 | Optional, 2–100 | Optional, 2–100; invoice uses school if omitted |
| `tradeName` | Optional, ≤100 | Forbidden | Forbidden |
| `address1` | Required, 3–100 | Optional group* | Required, 3–100 |
| `address2` | Optional, ≤100 | Optional group* | Optional, ≤100 |
| `city` | Required, 2–60 | Optional group* | Required, 2–60 |
| `pin` | Required, `^[1-9][0-9]{5}$` | Optional group* | Forbidden |
| `postalCode` | Forbidden | Forbidden | Optional, `^[A-Za-z0-9][A-Za-z0-9 -]{1,11}$` |

*B2C address1/city/PIN are all-or-nothing, including when address2 is provided, and become required
when the configured INR price × 100/118, rounded to paise, is at least INR 50,000.00 taxable.
Current taxable value: INR 32,203.39 at INR 38,000.00 inclusive. No PAN-shaped GSTIN restriction applies.
Forbidden fields are rejected even when empty. Omit absent optional fields; only address2 and a B2B
tradeName may be empty. The demo/admin licence contact contracts retain their existing field names.

Orders persist `customer_legal_name`, `customer_trade_name`, `customer_address1`, `customer_address2`,
`customer_city`, `customer_postal_code` (PIN in India) and `customer_gstin`. The order is the source of truth
for shop billing details until issuance; issued invoices retain their snapshots. Shop keys and their
replacements keep `customer_billing_name` and
`customer_billing_address` empty; school, name, e-mail, phone and GSTIN are copied as before, and notes
identify the shop order. Demo-contact billing values retain their existing behavior.
The Orders list/detail/CSV expose the invoice data; export invoice consumers fall back
to `customer_school` when the export's legal name is empty. The CSV's stable column order is:

```text
id,mode,created_at,accepted_at,paid_at,updated_at,customer_school,customer_name,customer_email,customer_phone,region,state,country,customer_gstin,customer_legal_name,customer_trade_name,customer_address1,customer_address2,customer_city,customer_postal_code,currency,amount,cf_order_id,cf_payment_id,payment_method,international_payment,status,last_attempt,key_id,refunded_at,terms_version,privacy_version,refund_version,email_status,email_sent_at
```

### Staging and shop go-live

`--env staging` (created 17 October 2026) is the Cashfree sandbox test copy:
`https://crator-licence-staging.siddharthkandwal-work.workers.dev`, serving the test site
`https://crator-site-staging.siddharthkandwal-work.workers.dev`, with an open shop, sandbox payments and
its own D1 database `crator-licence-staging`. Never share the production D1 database with staging.
Staging signs with its **own** Ed25519 key `stg-2026a` (only its public key is in `LEASE_VERIFY_KEYS`);
the app trusts only the `lic-*` keys, so a staging lease never works in the real app. Upload staging's
`SIGNING_KEYS`, `KEY_PEPPER` and `KEY_ENC_KEY` in one step with
`npx wrangler secret bulk <private-file.json> --env staging`, generated fresh, never production values.
Its admin host is a non-resolving placeholder, so the staging admin panel is unreachable.
Staging uses `ENVIRONMENT=production`, so dev authentication and clock overrides remain disabled.
Without `RESEND_API_KEY` its e-mail is `off` and the key shows only on screen; with Resend, set
`MAIL_FROM` to a verified sender first. The shop migrations have never run in production. Claude resets
the staging shop tables/migration state before applying the revised single `0007`; no migration is
applied by this task.

After the existing licensing deployment prerequisites below are met, the owner can enable checkout:

1. Whitelist `crator.eleway.in` in Cashfree and have USD/international order support enabled on the account.
2. Configure the webhook `https://crator-api.eleway.in/v1/shop/cashfree`, version **2026-01-01**, with
   payment success/failure/user-dropped and refund/auto-refund events. CHARGES never issues a key.
3. Verify the sending domain in Resend and confirm `licence@eleway.in` can send. Set the three secrets
   with `npx wrangler secret put CASHFREE_APP_ID --env production`,
   `npx wrangler secret put CASHFREE_SECRET_KEY --env production`, and
   `npx wrangler secret put RESEND_API_KEY --env production`. These commands publish a Worker version;
   keep `SHOP_OPEN=false` during setup. Never put credentials in TOML or reports.
4. Apply the single shop migration `0007_shop_orders.sql` to production after `0001`–`0006`,
   verify the production vars,
   then deploy the Worker. Confirm both cron triggers. Run the offline deployment checker against
   a fresh secret-name inventory; it reads names only, never secret values.
5. Exercise the complete flow in sandbox staging, including a duplicate webhook, closed-tab recovery,
   full/partial refunds and mail retry. Verify return/notify URLs and the protected Orders panel.
6. Set production `SHOP_OPEN="true"` and deploy that configuration only when the owner is ready.
   The checker now requires all three shop secrets. Production remains false in this repository.

The Worker keeps full validated contact values in the order. It sends Cashfree optional customer names
only at 3–100 characters and e-mails only up to 100 characters, Indian phones as ten national digits,
and international phones as `+` and digits. Spaces, hyphens, dots and parentheses are removed before
validating phones in both regions; stored Indian phones retain `+91`.
Create Order HTTP 400/401/403/422 marks the order failed with one `create_failed` event containing
only the status code. HTTP 409/429/5xx and network errors remain created for safety-net reconciliation;
all return 502 `payment_unavailable`. Status polls return their normal 200 body if reconciliation fails,
so the next eligible poll can retry. No live Cashfree/Resend call was made.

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

## Automatic GST invoices (SHOP-A round 4)

Invoicing is implemented and **off** in every committed environment: `INVOICES_ON="false"`.
`INVOICE_SAC` and `INVOICE_LUT_ARN` stay empty pending the CA. Nothing in this change deploys, uploads
secrets or calls live payment/mail services. The revised single `0007` also creates `invoice_counters`
and `invoices`; Claude must reset staging shop tables before reapplying it. `keys` is unchanged.

Plain vars are `INVOICES_ON`, `SELLER_LEGAL_NAME` (`Dauren Princely Global Pvt Ltd`), `SELLER_TRADE_NAME`
(`Eleway`), `SELLER_ADDRESS` (the contact-page address in TOML), `SELLER_GSTIN` (`07AALCD5390G1ZF`),
`SELLER_STATE_CODE` (`07`), `SELLER_EMAIL` (`shop.eleway@gmail.com`), `INVOICE_SAC`, `INVOICE_PREFIX`
(`CRT`) and `INVOICE_LUT_ARN`. The offline checker requires the seller fields, valid GSTIN checksum/state,
4–8 digit SAC and 1–4 uppercase letter prefix when enabled. LUT is optional for domestic invoices.
Use only printable Latin-1 for seller details. Existing invoices keep their stored seller/buyer
snapshots if any config changes. Order billing fields accept printable Latin-1 only; B2C may keep
a Unicode school name, which the invoice omits. Export needs a printable legal name or school fallback.

Enabled issuance runs directly after fulfilment, in one atomic D1 batch for counter and invoice.
Financial year is determined by the IST date of `paid_at`; `CRT/26-27/0001` begins at 1 April 2026
00:00 IST. Each FY sequence is padded to four digits and grows without truncation; the database
enforces sixteen characters and rolls a failed insert/counter increment back together. Keep the
prefix fixed within an FY. Concurrent retries create one invoice without gaps.

Domestic tax is integer GST-inclusive 18%: round-half-up taxable `total*100/118`. Delhi gets CGST/SGST
with the odd paise in SGST; other states get IGST. B2B uses the GSTIN state, B2C the chosen state.
Exports are zero-rated only with LUT; otherwise **Invoice needed** remains on the order. A later
owner issue action supplies the actual issue date, not a backdate; resolve missing invoices within
30 days of service. Refunds preserve invoices and flag **Credit note needed**. Credit notes remain
the owner's/CA's work and are not implemented here.

The owner panel has **Invoices**, PDF downloads, a paginated/formula-safe CA GSTR-1 working CSV and
**Issue missing invoice** on paid orders (enabled only with the switch and export LUT where needed).
It audits issue/list/download/export. The CSV has GSTIN, legal name, state/place of supply, kind,
currency, SAC, rate and all decimal amounts; the CA handles foreign-currency conversion/filing format.
It is not a portal import file. `POST /v1/shop/invoice {order,token}` downloads the same PDF with the
status route's shared rate limits/authentication. Status adds `invoice:{number}` when issued.
Licence e-mails attach the PDF as base64 and mention it in text/HTML. An invoice added after a
successful e-mail does not cause a resend; the owner may still explicitly resend.

The renderer uses one A4 PDF 1.4 page, text/lines, Helvetica/Helvetica-Bold, WinAnsi bytes and exact
xref offsets. It embeds no fonts and adds no dependencies or fetches. Number allocation is D1-only;
the cron's two-external-call budget remains unchanged. Tests validate byte structure/amounts and
bounded PDF size; they do not certify Cloudflare's 10 ms CPU budget. No speed benchmark was run.

CA checklist before changing the switch: **SAC 997331 vs 998434**, number/prefix format and capacity,
valid **LUT ARN** for the applicable FY and export eligibility/evidence, **signature wording** and
any IRN obligation, the **OIDAR B2C chosen-state address-on-record rule**, B2B registered-location
place of supply, the Rule 47 thirty-day service deadline and **credit notes**. See the detailed
[invoice contract and CBIC/IGST sources](../CONTRACT.md#automatic-shop-tax-invoices-disabled-pending-ca-confirmation).

Offline verification from `licensing/worker`:

```text
npm run typecheck
npm test
```

`test/invoices.test.ts` covers FY boundaries, concurrent fulfilment/issuance, number growth/rollback,
snapshots, tax splits/odd paise, export LUT gating, the off switch, WinAnsi/escaping/xref/PDF totals,
status/download authorization/rate limits, e-mail attachment/no resend, owner list/CSV/download/issue,
refund flags and dependency-free rendering. Deployment tests cover each configuration refusal.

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
