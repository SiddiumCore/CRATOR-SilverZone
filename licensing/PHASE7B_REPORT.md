# Phase 7b review fixes

Worktree: `D:/AI_Models/OMR_CRATOR_GENERIC_MODE/OMR_launch_web`, branch `launch-web`.
Only `licensing/` was edited during these fixes. The pre-existing `.gitignore` change was retained.
`OMR_launch` was not touched. Nothing was committed, deployed, published or sent to an external API.
All data and key material used for verification are synthetic/TEST-only.

## Changes

| File | Final change |
| --- | --- |
| `worker/src/aggregates.ts` | D1 JSON aggregation for daily usage; ticket/report max per key/day for all three overview windows. |
| `worker/src/admin.ts` | 100-key request cap, warmed crypto imports, bounded reads, export pagination, blocked-release cap, bound move cutoff. |
| `worker/src/db.ts` | Fingerprint candidates ranked in SQL with one returned PC; prior move/reset fixes retained. |
| `worker/src/public.ts` | Telemetry is one SQL json_each upsert after validating at most 31 reports/64 KiB. |
| `worker/src/telemetry.ts` | Schema validators compile field lists and regexes once per isolate; same validation and error paths. |
| `worker/src/http.ts` | JSON aggregate text response avoids parsing and serializing stored reports in the Worker. |
| `worker/src/auth.ts` | Certificate response capped at 64 KiB/100 keys; existing certificate cache and refresh controls retained. |
| `worker/src/lease.ts` | At most 100 blocked versions in signed leases; oversized legacy sets fail closed; reset cutoff retained. |
| `worker/src/panel.ts` | Readable security headers and authenticated asset delivery. |
| `worker/src/index.ts`, `types.ts` | Readable phase-7b routing/types; authenticated panel and ASSETS binding retained. |
| `worker/admin-ui/app.js` | Readable routing/loading/error/focus handling. |
| `worker/admin-ui/shared.js` | Readable API/errors, confirmations, tables, paging, download and clipboard helpers. |
| `worker/admin-ui/messages.js` | Readable confirmation/error sentences; text preserved. |
| `worker/admin-ui/forms.js` | Readable fields and paid/demo controls; form still permits up to 10,000 keys. |
| `worker/admin-ui/keys.js` | Sequential requests of 100, progress, first-error stop and combined successful-key display/download. |
| `worker/admin-ui/secrets.js` | Readable in-memory key display/copy/download, 25-key paging and ten-minute clearing. |
| `worker/admin-ui/detail.js` | Readable licence actions/templates; PC history pagination. |
| `worker/admin-ui/requests.js` | Readable templates/actions and 50-row request pages. |
| `worker/admin-ui/releases.js` | Readable templates/actions and 50-row policy pages. |
| `worker/admin-ui/overview.js`, `usage.js`, `audit.js` | Readable charts/counter tables/audit pages; existing interactions retained. |
| `worker/admin-ui/export.js` | Fetches all JSON/CSV pages, joins rows and keeps only the first CSV header. |
| `worker/admin-ui/panel.css`, `index.html` | One CSS declaration per line and readable HTML; layout/themes preserved. |
| `tools/check_deploy.mjs` and its test | Readable offline production-config preflight; no dependency or behavior change. |
| `sheets/CRATOR_Admin_Sync.gs` | All pages of all tables arrive before one atomic batch; one updateCells per tab, existing safeguards retained. |
| `sheets/test/sync.test.mjs` | Exact multi-page content/write assertions, different table lengths, invalid offsets and later-page failures. |
| `worker/test/admin.test.ts` | 100-key maximum replaces the old 10,000-key request test; uniqueness/storage/audit assertions retained. |
| `worker/test/auth.test.ts` | Owner/service-token assets checks plus certificate body/key caps. |
| `worker/test/cpu-budget.test.ts` | Exact aggregate references over 3,280 reports and 3,000 tickets; large table/PC paging, ingestion and cap checks. |
| `worker/test/phase7b.test.ts` | Prior sparse PATCH, reset, asset/security and dashboard tests retained and formatted. |
| `worker/test/browser_check.py` | All original checks plus 1,000-key batching, intermediate progress, partial failure and complete paged exports. |
| `worker/README.md`, `CONTRACT.md`, `sheets/README.md` | Route CPU bounds, request/page contracts, measurements and Sheet pagination. |
| `worker/migrations/0003_moves_reset.sql`, `wrangler.toml`, `package.json` | Prior phase-7b migration, assets/dev configuration and Node test integration retained. |

All 28 implementation/UI files checked have no lines longer than 140 characters. SQL and HTML
use multiline literals; CSS has one declaration per line; statements are not semicolon-chained.
The Worker never iterates over raw historical telemetry or ticket rows. Usage JSON is encoded by
D1 and passed through; CSV usage exports decode only their bounded daily aggregate records.

## CPU budget

The complete per-route table is under **CPU budget** in [worker/README.md](worker/README.md#cpu-budget).
The effective bounds are:

| Routes/work | Bound |
| --- | --- |
| Overview | SQL only: 6 key groups, 4 scalar rows, 3 scan windows; max per key/day merged in SQL. |
| Usage | 1-400 daily SQL aggregates; report arrays expanded/grouped in SQL. |
| Create keys | 100 keys per request; UI repeats up to 100 requests for a 10,000-key form batch. |
| Export | 500 default, 1,000 maximum, one lookahead row; JSON next or CSV X-Next-Offset. |
| Key lists, PC history, requests, releases, audit | 100 default, 1,000 maximum per page. |
| Key detail and PATCH/convert result | 100 default/1,000 max seats, 50 tickets, 100 events, 100 audits. |
| Key/PC/request writes and reveal | One target; bulk seat transfers/counts stay in SQL. |
| Activation/renew/offline | One matched PC returned by SQL; one signed lease, max 100 blocked versions. |
| Ticket/seal/deactivation | One PC/key/seat/ticket and fixed SQL operations; no per-scan loop. |
| Telemetry | 31 reports, 64 KiB body, compiled schema validators, one SQL upsert. |
| Admin auth/assets, settings, CORS | Fixed output/fetch; JWT 16 KiB, cert response 64 KiB/100 keys, one RSA verification. |
| Cron | Three SQL DELETE statements, no row materialization in Worker. |

Demo-request, release and PC history responses retain their arrays and add limit/offset/next.
Key detail uses seatsLimit/seatsOffset/seatsNext. The panel exposes those later pages.
CSV pages repeat their header; X-Next-Offset is absent at the end. JSON next is null at the end.
The Sheet collects every page before writing any mirrored tab.

The additional 100-blocked-version cap prevents unbounded signed lease work. New excess policies
are rejected atomically; legacy excess policies prevent lease issuance until the blocked set is
reduced. Cleanup intentionally stays three SQL deletes: database work can grow, Worker row work
cannot. Offset exports have stable ordering but are not a snapshot across concurrent mutations.

## Measurements

Five samples in local Wrangler dev on port 18792, isolated TEST database, fixed clock, direct IPv4
loopback connection with Host localhost:18792. Admin requests used the documented dev bypass.

| Request | Samples, ms | Median, ms |
| --- | --- | ---: |
| POST keys, count=100 | 60.660, 13.188, 13.300, 13.177, 13.514 | 13.300 |
| POST telemetry, 31 reports | 15.849, 15.750, 15.726, 16.393, 15.841 | 15.841 |

Bodies were 103 and 35,092 bytes respectively. All requests returned their expected success shape.
**Local wall time is only an upper-bound hint, not Cloudflare CPU time.** It includes transport,
Wrangler and D1 waits; the bypass omits Access JWT verification. No production CPU usage was
measured or certified. Metadata is in `p7b_check/fix/measurements.json` in the supplied scratchpad.

## Verification

| Command/check | Result |
| --- | --- |
| npm test, worker | 427 Worker tests in 8 files passed, 15.88 s; then 40 Node tests passed, 0.512 s. |
| Node deploy tests | 22 passed, included in npm test; also run directly. |
| Node Sheet tests | 18 passed, included in npm test; also run directly. |
| npm run typecheck | Passed. |
| omr Python: pytest tests/test_licensing_contract.py -q -o addopts='' | 4 passed, 0.06 s. |
| Playwright browser walkthrough | 198 checks passed: all original 180 plus 18 new; 62 screenshots; 0 console/JS/CSP errors. |
| Baseline browser-name comparison | No original checks missing; recorded in baseline-comparison.json. |
| Readability scan | 28 implementation/UI files; 0 lines over 140 characters. |
| git diff --check | Passed. |
| Wrangler shutdown | Stopped; local port 18792 checked closed. |

Browser output is under the user-requested scratchpad `codex/p7b_check/fix/`, including
browser-results.json, baseline-comparison.json, measurements.json and the 62 screenshots.
All desktop/phone sizes and both themes were exercised. Mobile overview and desktop dark detail
screenshots were also visually inspected. The requested Python contract tests were run; the full
application Python suite was outside this brief.

No implementation work remains. Production configuration, Google/Cloudflare account setup,
deployment and actual production CPU verification remain the owner's phase-8 work.
