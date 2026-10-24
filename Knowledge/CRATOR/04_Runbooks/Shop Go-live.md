---
type: runbook
status: current
platforms: [shared]
last_verified: 2026-10-23
tags: [crator, runbook/shop, payments, gst]
---

# Shop go-live

The ordered checklist for opening the Cashfree checkout and, later, the automatic GST invoices. Rationale and the
settled choices: [[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]]. The exact
commands live next to the code and are not copied here:

- `licensing/worker/README.md`, sections "Cashfree shop", "Staging and shop go-live", "Automatic GST invoices" and
  "Phase-8 deployment steps" (the deployment checker `licensing/tools/check_deploy.mjs`).
- `website/README.md`, section "Cashfree Buy pages".
- `licensing/CONTRACT.md`, sections "Website checkout" and "Automatic shop tax invoices".

State on 23 October 2026: built and pushed (`d093b81` to `68e597f`), **closed in production** (`SHOP_OPEN`,
`CHECKOUT_OPEN` and `INVOICES_ON` false; migration `0007_shop_orders.sql` not applied to the production D1). The
sandbox test copy runs on `siddharthkandwal-work.workers.dev`.

**Every step that deploys, sets a production secret, applies a migration or flips a switch needs the owner's
explicit go** ([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]). Marketing starts only
after the checkout works (owner, 13 October 2026).

## 1. The owner's accounts and advisers (before any deploy)

| # | Item | Who | Notes |
| --- | --- | --- | --- |
| 1 | Cashfree: enable USD (international) orders for test **and** live | Owner with Cashfree | The sandbox answered "order Currency not enabled" on 17 October 2026 |
| 2 | Cashfree: whitelist `crator.eleway.in`, set branding, create production keys | Owner | Keys go only into `wrangler secret put` (section 2, step 2). Whether the production keys are already set is unverified ([[Knowledge/CRATOR/01_Current/Open Questions\|Open Questions]]) |
| 3 | Resend: create the account, verify `eleway.in` as a sending domain (DNS records at Cloudflare), confirm `licence@eleway.in` can send | Owner, agent helps with DNS | `MAIL_FROM` is `CRATOR <licence@eleway.in>` |
| 4 | Lawyer: review Terms and Privacy (`legal/README.md`, `review: lawyer-pending`) | Owner | The shop's legal-text drafts of 17 October (`shop_legal_drafts.md`) are not in git; on 24 October 2026 they were still in a temporary Claude Code scratchpad ([[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch\|Recreate CRATOR from Scratch]], section 9). If that copy is gone, re-derive them from `licensing/CONTRACT.md` and `legal/` |
| 5 | CA: answer the invoice questions before `INVOICES_ON` | Owner with CA | SAC 997331 or 998434; number format `CRT/26-27/0001`; LUT ARN; computer-generated signature wording; IRN; credit notes; the OIDAR B2C rule; Rule 47 thirty-day deadline |

Items 1 to 4 gate the checkout; item 5 gates only the invoices.

## 2. Server and website (agent, each step on the owner's go)

1. Configure the Cashfree webhook `https://crator-api.eleway.in/v1/shop/cashfree`, version **2026-01-01**, with the
   payment success, failure, user-dropped, refund and auto-refund events.
2. Set the three production secrets with `npx wrangler secret put <NAME> --env production` for
   `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY` and `RESEND_API_KEY` (the owner pastes the values; each command
   publishes a Worker version, so `SHOP_OPEN` stays `"false"`). Never put a value in TOML, a report or this vault.
   Whether these are already set in production is unverified: a names-only file of 17 October 2026 lists all three
   ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]).
3. Apply `0007_shop_orders.sql` to the production D1 after `0001` to `0006`, check the production vars, deploy the
   Worker, confirm both cron triggers (`17 2 * * *`, `*/15 * * * *`), and run the deployment checker against a fresh
   secret-name inventory (names only).
4. Full sandbox run on the staging copy: a paid order, a duplicate webhook, closed-tab recovery, full and partial
   refunds, e-mail retry, the return and notify addresses, and the protected Orders panel. The README says the
   staging shop tables must be reset before the revised single `0007` is applied there; confirm that this was done
   ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]).
5. **Owner's go to open:** production `SHOP_OPEN="true"` and deploy the Worker; then `CHECKOUT_OPEN: true` in
   `website/config.json`, `node website/build.mjs --production`, the website checks, and deploy the website.
6. **Later, after the CA confirms:** fill `INVOICE_SAC` (and `INVOICE_LUT_ARN` for exports), set
   `INVOICES_ON="true"`, deploy, and issue one test invoice in sandbox first.

## 3. After each step

- Record what changed (switch, migration, Worker version) in [[Current_Progress]] and the
  [[Knowledge/CRATOR/01_Current/Status Dashboard|Status Dashboard]], replacing the "closed" facts.
- Tick the matching item in [[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]].
