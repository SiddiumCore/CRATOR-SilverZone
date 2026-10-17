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
`ticket_mismatch`, `seal_mismatch`, `rate_limited`, `payload_too_large`, `server_error`,
`unavailable`, `shop_closed`, `payment_unavailable`, `order_not_found`, and `invoice_not_found`.
Rate-limit errors use HTTP 429 and include integer `retryAfter` seconds.
The admin panel alone can also receive `invoice_fields_invalid` and `invoice_unavailable` (409) from
"Issue invoice"; the admin UI has its own text for them.

## Website checkout

Shop keys are paid licences: one PC for life, one year of updates, offline allowed and
`DEFAULT_MOVES` moves per year. They have `origin:"admin"` and do not consume the free-demo cap.
Prices come only from server variables: `SHOP_PRICE_INR_PAISE` (3800000, INR 38000.00 including GST)
and `SHOP_PRICE_USD_CENTS` (49900, USD 499.00).

Apply migrations `0001` through `0007` in order. `0007_shop_orders.sql` creates `orders`, `order_events`, `invoice_counters` and
`invoices` plus their indexes, including nullable `last_attempt`, invoice fields and stable CHECK
constraints. It leaves the `keys` schema unchanged. State/GST-code mappings, GSTIN checksums and the
taxable-value threshold are enforced by `shop-validation.ts`.
The shop migrations have never run in production; staging shop tables must be reset before this revised `0007`.

All four shop routes use POST. The browser routes require JSON (16 KiB maximum), return no-store responses,
and accept `SHOP_SITE_ORIGIN` with OPTIONS preflight (`POST, OPTIONS`; `Content-Type`). Other origins
receive `not_allowed` (403). Requests without Origin are allowed. Other public CORS rules are unchanged.
The webhook accepts any content type and has no CORS. All four routes return 503 `unavailable`
in the normal error envelope when `SHOP_OPEN` is not `"true"`, either Cashfree secret is absent,
or the mode/version is invalid. Payment/mail secrets are optional for licensing.
`shop_closed` (503) is reserved; closure returns `unavailable` as specified above.
Cashfree/network failures during creation or webhook reconciliation return `payment_unavailable` (502);
status polls retain the normal status response if reconciliation fails. Unknown orders or wrong tokens return
`order_not_found` (404). Validation/rate/internal failures reuse the existing error codes.

### `POST /v1/shop/orders`

```json
{"school":"TEST School","name":"TEST Buyer","email":"buyer@example.com","phone":"9876543210",
 "region":"india","state":"Delhi",
 "accept":{"terms":"2026-10-x","privacy":"2026-10-x","refund":"2026-10-x"}}
```

School/name are 2–80 characters; e-mail follows the demo contact rule (maximum 254). India requires
a state/UT name from `worker/src/shop-validation.ts` (28 states, 8 UTs and GST's `Other Territory`),
forbids `country`, and accepts 10 mobile digits starting 6–9, optionally prefixed with `+91` or `0`.
Spaces, hyphens, dots and parentheses are removed before phone validation in both regions; other
characters are rejected. Phone storage is `+91XXXXXXXXXX`. International requires uppercase alpha-2 `country` other than `IN`,
forbids `state`, and requires `+` followed by 8–15 digits with a nonzero first digit, excluding `+91`.
For example: `region:"international", country:"US", phone:"+14155550123", address1:"123 Test Road", city:"Test City"`,
omitting `state`.

Invoice details follow the CGST Rule 46 buyer-data requirements:

| Field | India with GSTIN (B2B) | India without GSTIN (B2C) | Outside India (export) |
| --- | --- | --- | --- |
| `gstin` | Required, uppercase `^[0-9]{2}[0-9A-Z]{13}$`, valid Luhn mod 36 checksum; prefix matches state's GST code | Absent | Forbidden |
| `legalName` | Required, 2–100 characters | Optional, 2–100 | Optional, 2–100; invoice uses `school` when absent |
| `tradeName` | Optional, up to 100 | Forbidden | Forbidden |
| `address1` | Required, 3–100 | Optional as a group* | Required, 3–100 |
| `address2` | Optional, up to 100 | Optional as a group* | Optional, up to 100 |
| `city` | Required, 2–60 | Optional as a group* | Required, 2–60 |
| `pin` | Required, `^[1-9][0-9]{5}$` | Optional as a group* | Forbidden |
| `postalCode` | Forbidden | Forbidden | Optional, `^[A-Za-z0-9][A-Za-z0-9 -]{1,11}$` |

*B2C address requires `address1`, `city` and `pin` together; `address2` also requires that group.
The group is mandatory when the INR taxable value, `price × 100/118` rounded to paise, reaches
INR 50,000.00. The current INR 38,000.00 price has taxable value INR 32,203.39. The check uses the
configured price, so a future price increase still requires invoice data. GSTIN does not require a
PAN-shaped registration body. Its first fourteen base-36 digits are weighted alternately 1,2;
each product's quotient and remainder on division by 36 are summed, and the last digit is
`"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[(36 - sum % 36) % 36]`.

All text must already be trimmed and contain no control characters or unpaired surrogates.
Lengths count Unicode characters, including non-BMP characters as one. Optional fields are omitted;
empty `address2`/B2B `tradeName` are allowed, but supplied names, GSTIN, address1, city, PIN and postal
code must satisfy their minimum lengths. Forbidden fields are rejected even when empty.
The former unstructured invoice fields are no longer accepted on shop orders. Each `accept`
version is a required nonempty string up to 32 characters; time is recorded by the server.
Unknown fields, including client amounts/currencies, are rejected. Limits: **10/hour/IP and
5/hour/e-mail**, using HMAC-hashed identifiers.

The server records a created order and calls Cashfree Create Order using a deterministic UUID
idempotency key. Order ids are `CRT` plus 20 Crockford base32 characters. A fresh 32-byte bearer
token is returned; only its peppered HMAC is stored. Return URL is
`SHOP_SITE_ORIGIN + /buy/done/?order=<id>&t=<token>`; notify URL is
`SHOP_API_ORIGIN + /v1/shop/cashfree`; both are at most 250 characters. Expiry is two days.
HTTP 200 response:

```json
{"order":"CRT00000000000000000000","token":"<base64url token>","sessionId":"<payment_session_id>",
 "mode":"sandbox","amount":"38000.00","currency":"INR"}
```

`mode` is `sandbox|production`; international defaults to `amount:"499.00", currency:"USD"`.
Cashfree receives optional `customer_name` only at 3–100 characters and `customer_email` only up to
100 characters; the order retains the full validated values. Indian phones are sent as ten national
digits, and international phones as `+` and digits.
Cashfree failure returns 502 `payment_unavailable`. Create Order HTTP 400/401/403/422 marks the order
`failed` and records one `create_failed` event containing only the status code. HTTP 409/429/5xx and
network failures leave it `created` for safety-net reconciliation.

### `POST /v1/shop/status`

```json
{"order":"CRT00000000000000000000","token":"<token>"}
```

The token HMAC is compared in constant time. Unknown orders, wrong tokens or a different configured
Cashfree mode return 404 `order_not_found`. A created order is reconciled if unchecked for five
seconds; simultaneous polls share an atomic check interval. A reconciliation error leaves the status
response available (200, normally `pending`); the next eligible poll and safety net retry. Limits: **120/hour/IP and
60/hour/authenticated order**. HTTP 200 response:

```json
{"status":"paid","school":"TEST School","amount":"38000.00","currency":"INR",
 "key":"CRTR-AAAAA-AAAAA-AAAAA-AAAAA","email":"sent","paidAt":1800000000,"maskedEmail":"b•••@example.com"}
```

`status` is `pending|unpaid|paid|failed|expired|refunded`. A stored `created` order normally maps to
`pending`, with no `attempt` field. Its `last_attempt` of `FAILED`/`VOID` instead returns
`status:"unpaid", attempt:"failed"`; `USER_DROPPED`/`CANCELLED` returns
`status:"unpaid", attempt:"cancelled"`. `unpaid` is not final: later polls can fulfil a PAID order.
`attempt` is absent from all other status bodies. Paid/failed/expired/refunded bodies are unchanged. `key` is
present only when paid; refreshes recover the same encrypted key. `email` is `pending|sent|failed|off`.
`paidAt` is Unix seconds, or null before fulfilment. The e-mail local part is masked to its first
character plus three bullets. Delivery runs in `waitUntil`, so a paid response may still say `pending`.

For ACTIVE orders, customer polls, failed/user-dropped webhooks and owner Reconcile also ask Get Payments.
Non-array responses fail reconciliation. Non-object entries and unknown payment statuses are ignored.
Any SUCCESS leaves `last_attempt` unchanged while Get Order catches up; otherwise any PENDING stores
`PENDING`. Otherwise the latest valid attempt by `Date.parse(payment_time)` wins; invalid times are
oldest, and ties use unsigned decimal `cf_payment_id` strings (longer first, then lexicographically
larger). No valid attempts stores `NOT_ATTEMPTED`. Only orders still `created` receive attempt updates.
These calls share Cashfree's helper, external-call budget and D1 endpoint rate limits.

Get Order HTTP 404 marks a `created` order older than 30 minutes `failed` and records one
`create_failed` event with `{"status":404}`, whether checked by poll, cron or owner Reconcile.
Younger orders retry; an order with a key or refund is never changed by this rule.

### `POST /v1/shop/cashfree`

A webhook is only a trigger. It never grants a licence from its own amount, currency or status.
Authenticate the exact raw body (maximum **64 KiB**) with
Base64(HMAC-SHA256(`x-webhook-timestamp + rawBody`, Cashfree client secret)), comparing decoded
signature bytes in constant time. Timestamp is milliseconds, with at most ±5 minutes skew.
Bad/missing signature/timestamp returns 401 `unauthorized` without database access.

Known payment/refund types extract `data.order.order_id`, `data.refund.order_id` or
`data.auto_refund.order_id`. Unknown types/orders return 200 and record nothing. Events retain short
identifier summaries, never the raw payload or card data. `PAYMENT_CHARGES_WEBHOOK` may be recorded
but never fulfils. Success, failure and dropped notifications all ask Get Order. Only PAID with
matching order amount/currency and a matching SUCCESS Get Payments entry fulfils. Mismatches record
an owner-visible event and issue no key. The key insert, order link, paid state and `order.fulfil`
audit share a guarded D1 transaction; concurrent triggers create one key. EXPIRED maps to `expired`,
TERMINATED to `failed`; a failed/cancelled attempt returns recoverable `unpaid` as above.
Paid state cannot regress on failure/expiry.

Refund notifications ask Get Refunds. Successful refunds in the stored currency for the retained
payment are deduplicated by refund id and summed. At the full amount, the order becomes refunded
and its key is cancelled through the admin cancellation path, with an `order.refund` audit.
Partial refunds stay paid and are flagged for review. An auto-refund of an extra payment attempt
does not cancel the retained payment's key. This server never initiates refunds. HTTP 200 acknowledges
completed database work; provider failure returns 502 for retry. E-mail is queued in `waitUntil`.

### Owner orders and recovery

These routes require the existing owner auth; the read-only Sheet principal is refused:

| Route | Result |
| --- | --- |
| `GET /admin/api/orders` | `{orders,limit,offset,next}`, newest first; filters `status`, `emailStatus`, `q` (school/name/e-mail/order id); default 100, max 1,000. |
| `GET /admin/api/orders/:id` | `{order,events}`, latest 100 events; no token HMAC, mail claim or plain key. |
| `GET /admin/api/orders/export.csv` | UTF-8 BOM CSV, invoice/contact/consent/payment/key/refund fields, ISO UTC dates and formula-safe cells; default 500, max 1,000; `X-Next-Offset` when more remain. |
| `POST /admin/api/orders/:id/reconcile` | JSON `{}`; reconcile payment/refund and try due e-mail; returns detail. |
| `POST /admin/api/orders/:id/email` | JSON `{}`; request e-mail again, including after sent; returns detail. |

Owner key replacement also moves the order link, so status and refund checks use the current key.
All owner order actions are audited. Orders list/detail and CSV include `last_attempt` and the invoice fields.
Orders store `customer_legal_name`, `customer_trade_name`, `customer_address1`, `customer_address2`,
`customer_city`, `customer_postal_code` (India's PIN or export postal code), and `customer_gstin`.
An omitted export legal name remains empty; invoice consumers use `customer_school` for the buyer's name.
The order is the source of truth for shop billing details until issuance; issued invoices retain immutable snapshots. Shop keys keep `customer_billing_name` and
`customer_billing_address` empty, including replacements. They retain school, name, e-mail, phone and
GSTIN; their notes identify the shop order. Demo-contact billing values keep their existing behavior.

CSV columns have this stable order (timestamps are ISO UTC; amounts have two decimals):

```text
id,mode,created_at,accepted_at,paid_at,updated_at,customer_school,customer_name,customer_email,customer_phone,region,state,country,customer_gstin,customer_legal_name,customer_trade_name,customer_address1,customer_address2,customer_city,customer_postal_code,currency,amount,cf_order_id,cf_payment_id,payment_method,international_payment,status,last_attempt,key_id,refunded_at,terms_version,privacy_version,refund_version,email_status,email_sent_at
```
Orders UI includes filters, event history, reconciliation, e-mail replay, CSV export and a key link.
`needs_review` flags mismatches and partial refunds.
Each e-mail attempt uses `<order id>-<attempt number>` as Resend's `Idempotency-Key`, with the
attempt number taken from `email_attempts` after the atomic claim. Owner resends and retries after
failure use a new key, including within Resend's 24-hour retention window.

The `*/15 * * * *` cron has a hard **two external calls total** per run, shared by Cashfree and Resend.
Priority is due e-mail retries, due created orders (youngest first), then due refund checks.
E-mail retries use five automatic attempts and 15-minute exponential backoff, with atomic claims
recoverable after ten minutes. Created reconciliation reserves two calls for Get Order and possible
Get Payments, so a remaining one-call slot waits for the next run; refunds can use that slot.
At most one created order is selected per run. `last_checked_at=NULL` is due; otherwise the elapsed
interval must be at least 15 minutes at age <1 hour, 1 hour at age 1–<6 hours, or 6 hours at age ≥6 hours.
Unscheduled work waits for another run. With nothing due, there are zero external calls.
Cron asks Cashfree before expiring created orders older than three days. Get Order 404
uses the 30-minute failed-create rule above; other provider failures remain for retry. Cron never asks
Get Payments for ACTIVE orders. Created orders with a `mismatch` event are skipped until the owner uses **Reconcile**.
The unique event index records `mismatch` and `create_failed` at most once per order, and `partial_refund`
once per distinct refunded total (stored in `cf_payment_id` for that event kind).
Paid refund checks cover payments within the last ten days, with `last_checked_at` NULL or strictly
older than 24 hours. Refund webhooks still reconcile immediately. D1 counters enforce Cashfree's endpoint
limits across public/admin/cron calls. The daily cleanup remains unchanged.

Owner-supplied staging measurements on 17 October 2026: the former cron used **54 ms and 30 ms CPU**
with about seven created orders; warm status polls (one Get Order plus D1) used **2–5 ms** and webhooks
**6–18 ms**. Workers Free allows 10 ms CPU per invocation. The smaller schedule and per-secret HMAC/AES
key-import caches reduce work; no new CPU measurement or deployment was performed in this round,
so these changes do not establish a measured sub-10-ms result. Fetch/D1 waiting does not consume CPU.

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

## Automatic shop tax invoices (disabled pending CA confirmation)

`INVOICES_ON="false"` is committed in every environment. Only the exact string `"true"` permits
issuance, immediately after successful fulfilment or through the owner's missing-invoice action.
It does not resend an already-sent licence e-mail. Existing invoices remain downloadable with the
switch off. This feature adds no dependencies or external calls to issuance or PDF rendering, and
preserves the safety net's maximum of two external calls per run.

All configuration is plain string vars:

| Variable | Initial value / meaning |
| --- | --- |
| `INVOICES_ON` | `"false"`; enable only after the CA checklist below |
| `SELLER_LEGAL_NAME` | `Dauren Princely Global Pvt Ltd` |
| `SELLER_TRADE_NAME` | `Eleway` |
| `SELLER_ADDRESS` | Contact-page address: B-2, Ansal Chamber-II, Bhikaji Cama Place, Swami Vivekananda Marg, R.K. Puram Sector 1, New Delhi, Delhi 110066 |
| `SELLER_GSTIN` | `07AALCD5390G1ZF` |
| `SELLER_STATE_CODE` | `07` (Delhi) |
| `SELLER_EMAIL` | `shop.eleway@gmail.com` |
| `INVOICE_SAC` | Empty until the CA confirms; 4–8 digits |
| `INVOICE_PREFIX` | `CRT`; 1–4 uppercase letters |
| `INVOICE_LUT_ARN` | Empty until a valid LUT is confirmed; exports require it |

`check_deploy.mjs` refuses an invalid switch. With invoicing on it requires all six seller vars,
printable Latin-1 text (at most 300 characters per seller value), valid seller e-mail, a supported
GST state code, GSTIN checksum and matching state, SAC and prefix. A supplied LUT must be trimmed,
printable Latin-1, at most 100 characters. Empty LUT permits domestic invoices only. Runtime issuance
also validates configuration before allocating a number.

`legalName`, `tradeName`, `address1`, `address2`, `city`, `postalCode` accept only U+0020–U+007E and
U+00A0–U+00FF, with their existing lengths and formats. Invalid characters produce the existing
friendly HTTP 400 `bad_request` with `field`; the stable error code is unchanged. Contact school/name
can still contain Unicode. B2C omits a non-printable school from the PDF. An export with a non-printable
school must supply a printable `legalName` (otherwise the field error is `legalName`). Stored order
billing fields also have printable Latin-1 CHECK constraints.

`invoice_counters(fy,last)` and `invoices` live in the revised single `0007`; it does not change `keys`.
Invoice rows store the number, unique order reference, FY, issue time, kind, currency, integer minor
amounts, rate in basis points, place of supply, SAC, LUT and immutable seller/buyer JSON snapshots.
The buyer snapshot includes the payment date and country name. Configuration, licence replacement or
later changes to an order do not change an issued PDF. Application code never updates/deletes invoices.

The FY comes from `paid_at` shifted to IST: 31 March 23:59 belongs to the preceding FY; 1 April
00:00 begins the next. `${PREFIX}/${FY}/${seq}` looks like `CRT/26-27/0001`; the sequence grows past
four digits without truncation. A D1 batch ensures the FY counter, increments only if this paid,
fulfilled order has no invoice, and inserts only when `changes()=1`. The invoice's unique order
constraint and 16-character number CHECK are enforced in the same transaction. Any insert failure
rolls back the counter, so retries/concurrent fulfilments do not consume an extra number. Keep the
prefix consistent during a financial year; number capacity depends on prefix length.

Domestic invoices are INR B2B when a GSTIN exists, otherwise B2C. Taxable paise are
`floor((total * 100 + 59) / 118)` using integer arithmetic, tax is the remainder, rate is 1800 bp.
Place of supply is the GSTIN prefix for B2B and chosen state for B2C. Delhi receives CGST
`floor(tax/2)` and SGST `tax-CGST`; other states receive the entire tax as IGST. The configured INR
3800000 total gives taxable 3220339, CGST 289830 + SGST 289831, or IGST 579661 paise.

Outside India is `EXPORT`: with LUT, taxable equals total in USD cents and all taxes/rate are zero.
The PDF includes country, address, postal code, LUT ARN and this endorsement:

> SUPPLY MEANT FOR EXPORT/SUPPLY TO SEZ UNIT OR SEZ DEVELOPER FOR AUTHORISED OPERATIONS UNDER BOND OR LETTER OF UNDERTAKING WITHOUT PAYMENT OF INTEGRATED TAX

Without LUT, no invoice/counter number is made; the paid order shows **Invoice needed**. The key can
still be delivered. After the owner supplies a LUT, the missing invoice can be issued in the panel.
Issue time is the actual issuance time, not backdated; financial year and payment date still use
`paid_at`. The owner must resolve missing invoices within the Rule 47 thirty-day service deadline.

The PDF is a small handwritten PDF 1.4, one A4 page, text and lines only, standard Helvetica and
Helvetica-Bold with WinAnsiEncoding. Printable Latin-1 is emitted as single bytes, PDF strings are
escaped, and stream lengths/xref offsets count bytes. It uses `INR`/`USD`, Indian INR grouping,
IST dates, **TAX INVOICE**, **ORIGINAL FOR RECIPIENT**, seller/recipient details, place of supply,
reverse-charge wording, the software licence item, SAC, quantity, tax breakdown, total, order/payment
reference and `This is a computer-generated invoice.` No PDF/font/image library is loaded.

`POST /v1/shop/status` adds `invoice:{number}` only when an invoice exists.
`POST /v1/shop/invoice` accepts the same `{order,token}`, origin rules, shop availability and shared
120/hour/IP + 60/hour/order limits, without reconciling payment or triggering e-mail. Wrong credentials
return `order_not_found` (404), no invoice returns `invoice_not_found` (404). Success returns
`application/pdf`, `Cache-Control: no-store`, and attachment filename `CRT-26-27-0001.pdf` (slashes
replaced with hyphens). A licence e-mail includes the same PDF via Resend's base64 `attachments`
array and mentions it in both text and HTML. Ordinary retries still obey the existing claims/backoff;
an invoice appearing after `email_status='sent'` does not trigger another e-mail. Explicit owner
resends remain available.

Owner-only, Access-protected routes (export service tokens remain denied):

| Route | Result |
| --- | --- |
| `GET /admin/api/invoices` | `{invoices,limit,offset,next}` with buyer/seller snapshots and all amounts; default 100, maximum 1000 |
| `GET /admin/api/invoices/<order>/pdf` | Snapshot PDF download; 404 when absent |
| `GET /admin/api/invoices/export.csv` | CA GSTR-1 working CSV, one row per invoice, BOM and formula-safe cells; default 500, maximum 1000; `X-Next-Offset` |
| `POST /admin/api/orders/<order>/invoice` with `{}` | Idempotently issue a missing invoice; 409 `invoice_unavailable` when off, unpaid or export without LUT |

The CSV contains number/date/order, GSTIN, legal name, state code, place of supply, country, kind,
currency, SAC, rate_bp, taxable/CGST/SGST/IGST/total decimal amounts and LUT. Amounts are in the stated
currency, without digit grouping; it is a CA working file, not a portal-upload schema or exchange-rate
conversion service. Invoice list, export, download, issue and order actions are audited. Orders show
`invoice_number`, `invoice_needed`, `credit_note_needed`; detail also supplies `can_issue_invoice`.
Refunded invoices are retained unchanged and flagged **Credit note needed** (also for partial refunds).
Credit-note preparation, numbering, delivery and GSTR-1 adjustment are out of scope and remain with the CA.

Before enabling, the CA must confirm:

- SAC **997331 vs 998434**, classification and rate for this lifetime software licence with one year of updates.
- The invoice number format/prefix, continuity per FY, sixteen-character capacity and actual issue-date handling.
- Valid LUT ARN for the applicable FY, export eligibility under IGST s.2(6), s.13(12), s.16 and Rule 96A,
  including receipt/evidence requirements. No LUT means no automatic export invoice.
- The signature requirement and the final computer-generated invoice wording, plus whether any e-invoice
  requirements apply to the seller; this implementation does not obtain an IRN.
- The chosen-state address-on-record rule for OIDAR B2C, and B2B registered-location place of supply
  under IGST s.12(2). Customer state must be accurate.
- Thirty-day service invoice handling under Rule 47, refunds/credit notes and the CA's GSTR-1 workflow.

Rule sources: [current CBIC Rule 46](https://taxinformation.cbic.gov.in/content-page/explore-rules/1000136/1000001),
[Rule 47](https://taxinformation.cbic.gov.in/content-page/explore-rules/1000138/1000001),
[Rule 48](https://taxinformation.cbic.gov.in/content-page/explore-rules/1000139/1000001),
and the [IGST Act](https://www.indiacode.nic.in/bitstream/123456789/2251/1/A201713.pdf).
Implementation follows the owner's specified treatment pending that CA confirmation.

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
