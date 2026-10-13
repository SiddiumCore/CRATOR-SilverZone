---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-10-13
tags: [crator, decision/adr, licensing, demo, website]
---

# ADR-028 — Self-serve free demo (no demo request form)

- Status: accepted
- Date: 2026-10-13
- Amends: [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025 — Licensing and demo]] (who
  creates demo keys) and the launch plan's point 5 ([[Knowledge/CRATOR/02_Product/Launch Plan|Launch Plan]]).
- Platforms: shared. The app, server and website parts are platform-neutral.

## Context

Until now a school asked for a demo on the website form, the owner approved it in the admin panel, and
the owner sent the demo key by hand. On 12 October 2026 the owner decided against the form: "I want that
anyone can now download CRATOR, as we are taking all these steps to protect it running it again on the
same PC." The protections already in place make human approval unnecessary:

- one demo per PC (the server matches the hashed PC parts and marks `pcs.demo_used`);
- a virtual machine gets 1,000 scans instead of 10,000;
- every demo batch is counted by the server (signed ticket before, seal after), so reinstalling or
  copying files resets nothing;
- demo outputs carry the DEMO marks and the demo's template protection.

## Decision

**In the app.** The first-run dialog is now "Start using CRATOR": school or institution name and the
Terms/Privacy agreement first (required for every path), then **Start free demo** with the line
"10,000 scans or 7 days, whichever comes first. One free demo per PC. Needs internet." and the usage
statistics notice, then "Have a licence key?" with the key field and **Activate**. A demo key from the
owner can still be entered there. The agent route is `POST /api/licence/demo/start`; the manager stores
the returned key exactly like an activated key, so renewals, tickets and seals are unchanged.

**On the server.** `POST /v1/demo/start` (an app route, no website CORS) takes the install id, hashed PC
parts, VM flag, app and OS details and the terms acceptance (required). In order:

1. 10 calls per network per day (the IP is kept only as a peppered hash in `rate_limits`).
2. If this PC already has a running demo, the same key and a fresh lease come back (a reinstall or lost
   local data); nothing new is created and the daily limit is not touched.
3. A PC that used its demo gets `demo_used_on_pc`, unless the owner pressed **Allow another demo**.
4. A new demo key (`origin='app'`, the school name from the terms, seats 1, no moves) is inserted and
   seated in **one D1 batch** whose SQL repeats every condition: the PC may take a demo, it has no
   running demo, and fewer than `DEMO_STARTS_PER_DAY` app demos were created in the last 24 hours. The
   same batch deletes the key again if no seat was taken. Two simultaneous starts from one PC therefore
   end with exactly one demo, and a failed start leaves no key behind.
5. **Allow another demo** now grants exactly one more demo: the start that uses it clears the allowance
   in the same batch, for a free start and for an owner-made demo key alike. Before this change the
   allowance stayed on, which with self-serve starts would have meant unlimited demos on that PC.

The daily limit `DEMO_STARTS_PER_DAY` defaults to **300** (owner confirmed on 12 October 2026). When it
is reached, only new free demos pause (`demo_busy`); running demos and licences are unaffected. The
admin overview shows free demos started from the app (7 and 30 days), a notice at 80% of the daily
limit and a stronger notice at the limit. Keys show their origin ("Started from the app" / "Made by
you") and the key list can filter by it.

**Removed.** `POST /v1/demo-request`, the admin "Demo requests" page and endpoints, the export option and
the Google Sheet sync entry for requests. Migration `0005_self_serve_demo.sql` adds `keys.origin` with an
index on `(origin, created_at)` and drops `demo_requests` (production had 0 rows, checked 12 October 2026).

**Website.** The `/demo/` page and its form are gone; every demo button says "Download the free demo" and
opens `/download/#free-demo`, where the three steps sit directly under the installer link. `/demo/`,
`/demo` and `/request-demo` redirect (301) to `/download/`. The page policy allows Cloudflare Web
Analytics (`script-src https://static.cloudflareinsights.com`, `connect-src https://cloudflareinsights.com`).
The privacy policy lists exactly what Start free demo sends and says the site sets no cookies;
Cloudflare may set a strictly necessary security cookie only when one of its checks runs.

## Why the limits are what they are

The free Cloudflare plan allows 100,000 Worker requests and 100,000 D1 rows written a day; when either
runs out, requests fail until midnight UTC (no charge). A demo start writes roughly 20–30 rows, index
rows included, so 300 demos use about 10% of the daily writes. The network limit stops one machine from
farming demos; the daily limit stops someone using many networks from exhausting the free quota, which
would otherwise block real activations, renewals and demo batches for the rest of the day.
Sources: [Workers limits](https://developers.cloudflare.com/workers/platform/limits/),
[D1 pricing and limits](https://developers.cloudflare.com/d1/platform/pricing/).

## Consequences

- No owner work per demo, and no waiting for schools.
- The owner no longer receives a name, email or phone per demo; the admin panel shows the school name
  typed in the app and the PC. (An optional contact field in the app was offered to the owner; not added.)
  **Amended 13 Oct 2026 by [[Knowledge/CRATOR/05_Decisions/ADR-031 - Demo Contact Details|ADR-031]]:** the demo now asks
  for name, mobile and e-mail (GST and billing optional), shown in the admin.
- A person who fakes hardware identifiers could start another demo. The network and daily limits bound
  this; the demo marks and template protection limit its value. Recorded in `licensing/worker/SECURITY_REVIEW.md`.
- Owner-made demo keys, paid keys, moves, offline licence files, tickets and seals are unchanged.

## Verification (13 October 2026)

- Worker: typecheck and 578 Vitest tests (including concurrent starts from one PC at limits 1 and 300,
  a concurrent race for the last place under the limit, rollback when the seat fails, one-time
  allowance, resume, VM allowance, terms, the network limit, removed routes, renew/ticket/seal with an
  app-started key, the overview fields and both overview notices), plus 41 deploy-checker and Sheet tests.
- App: 230 licensing and agent tests; web build and tests; headless dialog checks at 1280×900 and
  390×844 (separate demo and key errors, demo-only network-limit wording, phone-width fit).
- Website: preview build, 22 tests, 826 links on 13 pages with none broken; headless check that
  `#free-demo` lands with the download link and the steps visible on desktop and phone.
- Not yet: deployment. The Worker needs migration 0005 applied to production D1 and a redeploy; the
  website goes live after the owner's site changes and business details.
