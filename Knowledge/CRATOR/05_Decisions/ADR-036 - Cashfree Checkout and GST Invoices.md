---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-23
tags: [crator, decision/adr, shop, payments, gst]
---

# ADR-036: Cashfree checkout and automatic GST invoices, built and closed until the owner opens them

- Status: accepted (the shop decisions below are the owner's answers of 17 October 2026); built and pushed,
  **closed in production**. Atlas wrote this note unasked on 23 October 2026; reviewed and corrected with the
  owner's approval on 2026-10-24.
- Date: 2026-10-17 (recorded in this vault on 2026-10-23; until then it lived only in the Worker and website READMEs,
  the commit messages and Claude Code memory `cashfree-shop-status`)
- Platforms: shared (licence Worker and website only; no app change, so no [[mac_updates]] item)
- Amends: [[Knowledge/CRATOR/02_Product/Launch Plan|Launch Plan]] phase 9 and section 8, which planned Razorpay
- Source: the owner's messages of 13 and 17 October 2026 (Claude Code transcripts), commits `d093b81` to `68e597f`
  (17 October 2026), `licensing/worker/README.md`, `website/README.md`, `licensing/CONTRACT.md`

## Context

The Launch Plan (8 to 9 October 2026) put payments in phase 9, on Razorpay's hosted checkout, "later" and "together"
with the owner. Prices were set on 13 October 2026 ([[Knowledge/CRATOR/05_Decisions/ADR-029 - Lifetime Licence Works Offline|ADR-029]]:
₹38,000 including GST in India, US$499 outside India). The owner tied marketing to the gateway (13 October 2026):
"Till there is no payment gateway there will be no marketing, therefore no one except me and my partner will visit
the site for testing. The payment gateway will be implemented by the next week."

On 17 October 2026 (09:01 IST) the owner chose Cashfree: "Cashfree payment gateway, already signed in and ready to
go, you have to implement it ... Read their docs and implement this on our site, international payments are on.
Tell me if you need anything from me".

## Decision

- **Gateway:** Cashfree Payment Gateway, API version `2026-01-01`, redirect checkout. Cards, UPI and bank details are
  entered only on Cashfree's hosted page; the website loads Cashfree's SDK only after the server has created the
  order. (Free Cloudflare services may not collect card data: Launch Plan section 8.)
- **The server sets the charge:** INR 38,000.00 including GST in India (`SHOP_PRICE_INR_PAISE` `3800000`), USD 499.00
  outside India (`SHOP_PRICE_USD_CENTS` `49900`). The browser never sends a price. The webhook
  `/v1/shop/cashfree` is only a trigger: the Worker confirms the payment with Cashfree's API before it issues a key.
- **Delivery:** one paid key per order (the existing paid defaults, `origin=admin`), shown on the order page and
  e-mailed through Resend from `licence@eleway.in` (`MAIL_FROM`). Without `RESEND_API_KEY` the key shows only on
  screen.
- **Safety net:** a `*/15 * * * *` cron with a hard budget of two Cashfree or Resend calls per run catches closed tabs,
  retries e-mails and detects refunds. Refunds are made in the Cashfree dashboard, never by the Worker.
- **Owner decisions of 17 October 2026** (his answers at 09:23 and 10:56 IST; settled, do not reopen: memory
  `cashfree-shop-status`):
  - Stay on **Workers Free** (asked whether to upgrade to Workers Paid, the owner answered "I want it to be free
    currenlty, why are we using workers?"; the safety net was redesigned to at most two provider calls per run).
  - **No GSTIN auto-fill** for now: manual entry with format and checksum checks, no lookup service.
  - **Automatic GST invoices** e-mailed with the key, switched on **only after the CA confirms**.
  - GSTIN `07AALCD5390G1ZF` is active, so "including GST" stays. Outside India pays US$499.
  - The key is shown on screen and e-mailed via Resend's free plan. A separate sandbox test copy is used for testing.
- **Automatic GST invoices** (`68e597f`): one A4 PDF per paid order, numbered `CRT/26-27/0001` per Indian financial
  year; CGST and SGST for Delhi, IGST elsewhere; exports zero-rated only with an LUT; refunds flag **Credit note
  needed**. Off (`INVOICES_ON="false"`) with `INVOICE_SAC` and `INVOICE_LUT_ARN` empty until the CA answers.
- **Production stays closed:** `SHOP_OPEN="false"` and `INVOICES_ON="false"` in `licensing/worker/wrangler.toml`,
  `CHECKOUT_OPEN: false` in `website/config.json`, and migration `0007_shop_orders.sql` not applied to the production
  D1. A closed checkout builds exactly the earlier website pages, and the three shop routes answer 503 `unavailable`.
- **Sandbox test copy** (17 October 2026): Worker `crator-licence-staging` and site `crator-site-staging` on
  `siddharthkandwal-work.workers.dev`, its own D1 `crator-licence-staging`, its own signing key `stg-2026a` (the app
  trusts only `lic-*` keys, so a staging lease never works in the real app), a fake seller and the `TEST` invoice
  prefix. The owner set the sandbox Cashfree keys with `wrangler secret put --env staging`.

## Alternatives considered

- **Razorpay hosted checkout** (Launch Plan phase 9): replaced by the owner's choice of Cashfree, whose merchant
  account was already set up.
- **Invoices made by hand** by the owner and the CA from the admin Orders list and CSV: the owner chose automatic
  invoices behind a switch instead. The Orders view, the CA's CSV and **Issue missing invoice** remain for exceptions.
- **Workers Paid plan** (USD 5 a month minimum): not chosen; the safety net was made to fit Workers Free.
- **GSTIN lookup and auto-fill:** deferred.

## Consequences and risks

- Nothing can be sold until the go-live steps are done:
  [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]]. Marketing waits for it (owner, 13 October 2026).
- Workers Free allows 10 ms of CPU per invocation. Owner-supplied staging measurements on 17 October 2026: status
  polls 2 to 5 ms, webhooks 6 to 18 ms; the README records that there is no measured guarantee that every
  invocation fits 10 ms.
- Invoices wait on the CA's answers (SAC 997331 or 998434, number format, LUT ARN, signature wording, IRN, credit
  notes, the OIDAR B2C rule). A missing invoice must be resolved within 30 days of service (Rule 47; sources in
  `licensing/CONTRACT.md`).
- The legal texts are still `review: lawyer-pending` (`legal/README.md`).
- A refunded lifetime licence keeps working on a PC that never connects again (ADR-029, accepted).

## Invariants

- The browser never sets a price; card data never touches CRATOR's servers.
- Production and staging never share a D1 database or a signing key.
- Production switches (`SHOP_OPEN`, `CHECKOUT_OPEN`, `INVOICES_ON`) change only on the owner's explicit go
  ([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]).
- No credential in TOML, reports, logs or this vault; secret names only
  ([[Knowledge/CRATOR/07_Reference/Configuration and Secrets|Configuration and Secrets]]).

## Validation

- Offline tests: `npm test` and `npm run typecheck` in `licensing/worker` (`test/shop.test.ts`,
  `shop-validation.test.ts`, `invoices.test.ts`); the website's Node tests plus `website/test/shop_browser_test.py`
  (Playwright, outside network blocked, Cashfree mocked). These tests make no live Cashfree or Resend call; the full
  sandbox end-to-end run is a go-live step.
- Checked read-only on 23 October 2026: the production vars in `wrangler.toml`, `website/config.json`
  (`CHECKOUT_OPEN: false`, `CASHFREE_MODE: "production"`), and `https://crator.eleway.in/buy/` answering 404.

## Related code and notes

- `licensing/worker/src/shop.ts`, `shop-admin.ts`, `shop-validation.ts`, `invoices.ts`, `invoice-fonts.ts`;
  `licensing/worker/migrations/0007_shop_orders.sql`; `website/src/buy-page.mjs`, `buy.mjs`, `shop-countries.mjs`.
- Contracts and steps: `licensing/CONTRACT.md` ("Website checkout", "Automatic shop tax invoices"),
  `licensing/worker/README.md` ("Cashfree shop", "Staging and shop go-live", "Automatic GST invoices"),
  `website/README.md` ("Cashfree Buy pages").
- [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]],
  [[Knowledge/CRATOR/05_Decisions/ADR-029 - Lifetime Licence Works Offline|ADR-029]],
  [[Knowledge/CRATOR/02_Product/Launch Plan|Launch Plan]].
