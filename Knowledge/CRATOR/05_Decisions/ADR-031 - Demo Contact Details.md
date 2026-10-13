---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-13
tags: [crator, decision/adr, licensing, demo, privacy]
---

# ADR-031 — The free demo asks for contact details; GST and billing optional

- Status: accepted
- Date: 2026-10-13
- Amends: [[Knowledge/CRATOR/05_Decisions/ADR-028 - Self-serve Free Demo|ADR-028 — Self-serve free demo]]
  (its consequence "the owner no longer receives a name, email or phone per demo").
- Platforms: shared. The app, server and admin parts are platform-neutral.

## Context

With the self-serve demo (ADR-028) the owner saw only the school name typed in the app. On 13 October 2026
the owner asked: "when the user downloads demo or program, it asks for user name, email and number, and only
after filling that the demo starts; the data should be available in admin also", and then "in optional put
GST details and billing detail".

The form belongs in the app, at **Start free demo**, not on the website: the installer link is public, so a
website form before the download could simply be skipped. The licence server is the only place a demo can
start, so it is the right place to require the details.

## Decision

**App.** The "Start using CRATOR" dialog keeps the school name and the Terms/Privacy agreement first, then a
"Start your free demo" section: **Your name**, **Mobile number** and **E-mail** (required), and a collapsed
"GST and billing details (optional)" section with **GSTIN**, **Billing name** and **Billing address**. The
fields are checked as they are typed (an e-mail with a domain; a mobile number of 7–15 digits, optionally
with `+` and the country code; a GSTIN in the standard 15-character format, shown in capitals), and
**Start free demo** stays disabled until the required details are valid. A one-line notice explains the use
("to help with your demo and, if you buy, for your invoice") with the Privacy policy link. The licence-key
path ("Have a licence key?") needs none of these details. `src/licensing/contact.py` applies the server's
rules before sending (lengths in UTF-16 units, as the server counts them).

**Server.** `POST /v1/demo/start` requires a `contact` object (`licensing/worker/src/contact.ts`):
`name` (2–80), `email` (≤ 254), `phone` (≤ 40, 7–15 digits) and the optional `gstin` (≤ 15, format checked),
`billingName` (≤ 80) and `billingAddress` (≤ 300, line breaks allowed). Unknown fields, control characters
and leading/trailing spaces are refused. A new demo stores the details on its key (`customer_name`,
`customer_email`, `customer_phone`, `customer_school` from the terms); a resumed demo (reinstall on the same
PC) keeps the newest details. Migration `0006_demo_contact.sql` adds `customer_gstin`,
`customer_billing_name` and `customer_billing_address` (applied to production D1 on 13 October 2026).

The GSTIN check is **format only**. A check-digit test was left out on purpose: a wrong implementation would
refuse a real customer's GSTIN, and a typo in an optional field can be corrected in the admin later.

**Admin.** The key list shows the name, e-mail and mobile under the school; key details show GSTIN, billing
name and billing address; the edit form has an optional "Billing details" section (GSTIN format checked);
search covers GSTIN and billing name; the keys export includes the three columns; replacing a key carries
them over; admin-made keys can be created with them.

**Privacy and terms (version 2026-10-4).** The Privacy policy's summary, its "Start free demo in the app"
row and a new purpose row describe the contact and optional billing details: used to help with the demo,
reply about buying and, if the school buys, prepare its GST invoice; no unrelated marketing; never sold.
Terms and Contact describe the new steps. The Terms acceptance version stays 2026-10-3 (a text-only change).
The website's Download page lists the new steps ("No key needed. GST and billing details are optional.").

## Consequences

- Every free demo now gives the owner a name, mobile number and e-mail in the admin panel, and optionally the
  details needed for a GST invoice.
- The demo has a short form again. It still needs no key and no approval.
- Personal contact details now pass through the licence server; they live in the existing customer columns,
  covered by the existing retention row ("Licence, PC, acceptance and customer records") and the admin's
  Cloudflare Access protection.
- Older app builds without the form can no longer start a demo (`bad_request`, field `contact`). None were
  published.

## Verification (13 October 2026)

- Licence server: typecheck and 597 Vitest tests, including required and malformed details, optional billing
  with line breaks, resume keeping the newest details, admin create/edit/search/export/replace with GSTIN
  checks.
- App: 178 licence, contact, legal and build tests; headless dialog checks at 1440×900 and 1280×720 (errors
  under each field, GSTIN in capitals, Start enabled only when everything required is valid).
- Live: after deployment, `crator-api.eleway.in` refuses a demo start without contact (`field: contact`) and
  with a malformed e-mail (`field: contact.email`) before any database write.
- Website: 30 tests on the 2026-10-4 texts and the new Download steps.
