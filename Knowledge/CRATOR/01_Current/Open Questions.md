---
type: status
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-25
tags: [crator, status/questions]
---

# Open questions

Facts that could not be verified, and decisions only the owner can make.
When one is answered: record the answer, its date and the owner's words, move the outcome into its
canonical note, and tick it here. Raised on 23 October 2026 during the vault reconciliation unless stated otherwise.

## Unverified facts (notes left unchanged until confirmed)

- [ ] **Production shop secrets.** The git-ignored names-only inventory `licensing/worker/secret-names.production.json`
  (17 October 2026, 09:32 IST) lists `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY` and `RESEND_API_KEY` for production,
  while the Claude Code memory of 12:15 IST the same day says the production keys are still pending. Not checked live,
  because that needs the owner's Cloudflare login. Check: `npx wrangler secret list --env production` (names only).
- [ ] **Staging shop tables.** `licensing/worker/README.md` says the staging shop tables must be reset before the
  revised single `0007` is applied there. Whether that was done is not recorded.
- [ ] **Sheet service token.** Where the owner keeps the Cloudflare Access service-token secret outside the Apps
  Script properties is not recorded in the repository (the Atlas brief of 23 October 2026 says Apple Passwords).
- [ ] **Batch names.** What the letters in the owner's batch names mean (E and R in EBSR, RBSR; JR and SR) is not
  explained anywhere.
- [ ] **Benchmark set.** Which folder the "5,000 benchmark sheets" row of the 17 October speed table in
  [[Current_Progress]] used (possibly the synthetic batch named in `website/SPEED.md`).

## Owner decisions

- [ ] **Next release.** Version number (2.0.1 or another), scope freeze and date. In source since 2.0.0: the F-fixes,
  the Tab fixes and the new grievance e-mail ([[Knowledge/CRATOR/01_Current/Status Dashboard|Status Dashboard]]), and
  the inspection fixes of 24 to 25 October 2026 (uncommitted until the owner approves). It needs a Mac build of the
  same version, and its Windows build uses `-NewLauncher` once
  ([[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]): 2.0.0 users install it with the
  installer once.
- [ ] **Inspection items waiting for the owner** (raised 24 to 25 October 2026; options in
  [[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]): the reading validation
  session for E2, E8 and P1 (chosen on 24 October 2026, not held yet; Atlas proposes adding P4); E5 keeping work on Stop and resuming after a
  crash; D4 regenerating the preset images; U8 the launcher hash in `release.json`; U11 a message when port 5757 is
  taken; Lc5 the licence state file's fingerprint tolerance; the Worker and website deploys Lc1 (server half), Lc8,
  Lc9, Lc10.
- [ ] **Commit the inspection fixes.** Edited and tested on 24 to 25 October 2026, not committed: source and the UI
  build (`docs/`, `web/dist`) in separate commits, as the repository's rule says.
- [ ] **Mac acceptance.** CHG-20261016-01/02 are verified on the Mac and await the owner's acceptance ([[mac_updates]]).
- [ ] **Shop go-live items.** Cashfree USD enablement, Resend account and DNS, the CA's answers and the lawyer's
  review ([[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]]).
- [ ] **Domain renewal.** `eleway.in` expires on 23 January 2027 (registry RDAP, checked 23 October 2026). Is
  auto-renew on at GoDaddy?
- [ ] **Ideas waiting for a decision** ([[Current_Progress]]): the local AI assistant (Guide search plus a small local
  model); learning boxed ICR from reviewers' corrections; AI plus offline agreement as a safe combination (not
  measured); retraining the readers on full-resolution scans (deferred).
- [ ] **Later purchases and registrations** (Launch Plan and [[Current_Progress]]): a code-signing certificate, an
  Apple Developer account with notarization, Udyam, trademark and copyright registration.

## Gaps only the owner can fill

- [ ] **Accounts and recovery.** Who owns, and how to recover, each account: GitHub `SiddiumCore`, Cloudflare, GoDaddy,
  the Google account and its Cloud OAuth client, Cashfree, Resend. Record locations and recovery routes only, never
  passwords or codes.
- [ ] **Customers and sales.** The customer and lead list, how demo contact details are followed up, the support
  process, the marketing plan for after the checkout opens, and who already uses earlier versions (for example the
  client PC where the designer once failed).
- [ ] **Backups.** The git-ignored local files and the sibling `CRATOR_Film` and `CRATOR_Tutorial` folders are not on
  GitHub ([[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]]). Where are they
  backed up?
- [ ] **Tutorial.** The tutorial video shows v1.2.0; a 2.0 tutorial needs a fresh recording. When?

## Suggested repository changes (need a code session and the owner's approval)

- [ ] A lock or `requirements-test.txt` for the `omr` test extras (`jsonschema`, `playwright`, `scikit-image`,
  `scipy`, `pytest-asyncio`, `pytest-mock`), so a new PC gets the same test environment
  ([[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch|Recreate CRATOR from Scratch]]).
- [ ] A short root `AGENTS.md` that points any agent to [[Current_Progress]] and the Owner Rules note (there is no
  `CLAUDE.md` or `AGENTS.md` in the repository).
- [ ] Rebuild the lost reading-validation scripts inside the repository, and copy in the Codex rules file (on
  24 October 2026 still only in a temporary Claude Code scratchpad), so they cannot be lost.
