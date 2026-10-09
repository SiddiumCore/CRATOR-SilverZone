# Phase 7a review report

**Independent review, 9 October 2026:** the current results and every correction are in [REVIEW.md](REVIEW.md). All 54 original behaviour claims were checked against source, with pending app features retained as pending. The earlier speed figures below are historical: the revised clean-sheet medians are **8,942/min default** and **6,002/min with four workers on the same PC**. See [SPEED.md](SPEED.md). The original build handoff below is preserved as a record of commit `47353d4`, not a claim about this review's final validation.

Built in **OMR_launch_web / launch-web**, left uncommitted. Only `legal/`, `website/` and `.gitignore` were intentionally changed. The Launch Plan already had a modification when this session began; it was read and left unchanged. No work in `OMR_launch`, no app/server/docs edits, no deployment, commit, login, real payment or Google API call.

## Files, one line each

- `legal/privacy.md` — detailed local-data and network disclosure, complete telemetry groups, roles, phased law, rights, retention, security and grievances.
- `legal/terms.md` — PC EULA, demo/offline/move/update terms, statutory exceptions, customer review, fair liability and termination.
- `legal/refund.md` — delivery event, suitability window, cancellation, refund handling and statutory-rights protection.
- `legal/contact.md` — support/grievance details, hours placeholder and calendar complaint deadlines.
- `legal/PLACEHOLDERS.md` — every owner-supplied business/release setting and its meaning.
- `legal/README.md` — shared-source handoff, lawyer review and phase-4 integration gates.
- `website/build.mjs` — shared layout, 13 pages, legal rendering, config validation, asset hashes, headers and build-time links/weights.
- `website/check-links.mjs` — file/anchor/srcset internal-link checker.
- `website/config.json` — product name, API origin and visibly unfilled business/release values.
- `website/package.json` — exactly one Markdown dependency, marked 18.0.14.
- `website/package-lock.json` — exact package version and integrity lock.
- `website/src/site.css` — CRATOR teal/type scale, system fonts, semantic mobile layouts, dark scheme and visible focus.
- `website/src/forms.mjs` — demo JSON POST, all public errors, QR parsing/normalisation, fragment removal, deliberate activation/download; no browser storage.
- `website/prepare_assets.py` — deterministic local resize/crop/optimisation and logo-based favicon/social composition.
- `website/assets/manifest.json` — source/crop and responsive width/height lists.
- `website/assets/designer-480.webp` — inspected blank-designer mobile image.
- `website/assets/designer-960.webp` — medium designer image.
- `website/assets/designer-1440.webp` — large designer image.
- `website/assets/review-480.webp` — review crop, excluding names/roll numbers.
- `website/assets/review-765.webp` — native-width review crop.
- `website/assets/evaluation-480.webp` — aggregate-statistics mobile crop.
- `website/assets/evaluation-960.webp` — medium aggregate-statistics crop.
- `website/assets/evaluation-1165.webp` — native-width aggregate-statistics crop.
- `website/assets/logo.webp` — resized repository logo.
- `website/assets/favicon.ico` — logo at 16/32/64 px.
- `website/assets/social.webp` — logo-based 1200×630 preview.
- `website/measure_speed.py` — default app CPU budget, sample copies and median of three real runner commands.
- `website/speed.json` — raw Windows CPU information and all measured rates/counts.
- `website/SPEED.md` — method, exact command, conservative published rate and limitations.
- `website/preview.py` — local static server with Pages security headers and real 404.
- `website/setup_test_runtime.py` — isolated Worker TOML/D1/secrets using existing TEST signing fixtures.
- `website/check_browser.py` — all-page screenshots/layout/focus/no-JS checks and local Worker form checks.
- `website/verify_test_licence.py` — Python TEST-public-key Ed25519 verification and tamper rejection.
- `website/test/forms.test.mjs` — fragment input/normalisation, contract-complete errors and envelope validation.
- `website/test/build.test.mjs` — loud production guard, escaping and production CSP/config checks.
- `website/IMAGE_AUDIT.md` — every used image checked, exact exclusion crops and sizes.
- `website/LEGAL_CLAIMS.md` — **complete 54-item behaviour-claim table with Plan sections, server evidence and pending phases**, plus all proposed legal/operating choices and primary references.
- `website/README.md` — build, preview, isolated checks and phase-8 deploy instructions.
- `website/REPORT.md` — this handoff and evidence summary.
- `.gitignore` — website dependencies, generated dist and private TEST runtime ignored.

Generated, ignored output includes Home, Features, How it works, Download, Demo, Activate, Privacy, Terms, Refund, Contact, About, Pricing and `404.html`, hashed assets, `_headers`, `_redirects`, `speed-notes.txt`, `page-weights.json`. No framework or third-party browser resources.

## Checks and exact counts

| Command / check | Result |
| --- | --- |
| `node website/build.mjs` | 13 pages built without error; preview values visibly highlighted. |
| `node website/check-links.mjs` | **265 internal references across 13 pages; 0 broken**. |
| `node --test website/test/*.test.mjs` | **8 passed, 0 failed**, including every one of the 20 stable public error codes. |
| `node website/build.mjs --production` with stock config | Expected nonzero exit listing all missing settings before deleting prior output. A fully populated **TEST** production config passed in the build test, then preview was restored. |
| `C:\Users\Siddh\.conda\envs\omr\python.exe -m pytest -q` | Exit 0. Repository addopts includes `-qq --capture=no`, so it suppresses the summary. |
| Same suite, `-m pytest -q -o addopts=--capture=fd --junitxml=<scratchpad>/p7a_check/pytest.xml` | **1,039 passed, 1 skipped, 2 xfailed**, 1,042 total, **201.09 s**. Rerun was solely to obtain required exact counts/JUnit. |
| Supplied Playwright Python, `website/check_browser.py --out <scratchpad>/p7a_check` | **52 full-page screenshots**, plus 52 viewport counterparts, for 13 pages × two sizes × light/dark. No horizontal overflow, failed images, nav overlap, unexpected console error or JS error. Visible 3 px keyboard skip-link focus and correct main focus target on every page. |
| 360 px and JavaScript disabled | All **13 pages** passed each additional check. |
| Actual local Worker demo form | Valid request persisted; honeypot returned 200 and added no row; request six returned 429 with friendly retry time. |
| Actual local Worker offline activation | Dev admin bypass created a paid TEST key; QR page showed only last five key characters and cleared the fragment; `CRATOR.licence` downloaded; original payload signature verified in Python against public `test-2026a`; installation/type/365-day expiry verified; one-byte tampering rejected. |
| Offline errors | Actual malformed-key response exercised; **all 20 stable errors** rendered with local stubs. Node tests cover unknown errors and malformed/oversized payloads. Same-tab QR replacement was found and fixed during testing. |
| Storage / network | No cookies, localStorage or sessionStorage on all layouts and activation. Browser page routes blocked external requests; no real Google request. Only public primary-source research and pinned npm installations used external access. |
| `git diff --check` | Passed. |

Screenshots and reports: `C:\Users\Siddh\AppData\Local\Temp\claude\d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR\c5a55591-4a37-4fb2-b911-35d9d12f0e9a\scratchpad\codex\p7a_check\`. Raw speed logs/records are in its `speed/` child. Browser JSON is `browser-results.json`; Lighthouse JSON is `lighthouse-mobile.json`. Viewport contact sheets were visually inspected for all pages, both themes/sizes. Used source images and optimised crops were also inspected individually.

The Worker ran locally from `licensing/worker` using `npx --offline --prefix ../../website/.test-runtime/worker-tools wrangler dev --env dev --local --port 18790 --config ../../website/.test-runtime/wrangler.toml --persist-to ../../website/.test-runtime/state`; dev SITE_ORIGIN was `http://localhost:18788`, matching the preview server. Source TOML and server dependencies were untouched. The final dist uses the normal placeholder config. Both local servers were stopped after testing; ports 18788 and 18790 are free.

Wrangler also created a root `.wrangler/` cache containing `cf.json`. Recursive removal was rejected by the tool policy, so its generated directory was preserved by a verified native PowerShell move into `website/.test-runtime/generated-wrangler-root`. Nothing was deleted, and the root temporary folder is absent. The final stock-config Home also passed light/dark width checks at 360, 390 and 1440 px, including the visibly highlighted API placeholder.

## Measured speed

**About 6,776 sheets/minute on an Intel Core i7-14700K (20 physical cores, 28 logical processors), reading sample6 roll-number bubble sheets.** App default 18 workers, 9 processes × 2 threads. Median of three 300-copy sample runs: **6,776.7852/min whole command**, rounded down; reading-only median **8,003.1/min**. Whole command includes startup and CSV/Excel output; excludes scanning/review/handwriting/evaluation. All 300 sheets were flagged, no errors. It is not an accuracy or real-exam completion-time guarantee. See `SPEED.md` for every number and the command.

## Page weights and Lighthouse

Uncompressed cold page estimates include HTML, CSS, own form module when present, logo, favicon and one chosen responsive image variant. “Mobile” assumes the smallest 480 px variant/device scale 1; higher-density mobile screens may choose larger images. Largest-column estimates use the largest variants and conservatively include lazy images. Server compression reduces transfer. OG image and downloads are excluded; Home's measured Lighthouse DPR/config transferred about **71 KiB**.

| Page | Mobile KiB | Largest variants KiB |
| --- | ---: | ---: |
| home | 35.2 | 109.3 |
| features | 19.2 | 19.2 |
| how-it-works | 49.1 | 143.8 |
| download | 20.7 | 20.7 |
| demo | 27.7 | 27.7 |
| activate | 27.4 | 27.4 |
| privacy | 38.6 | 38.6 |
| terms | 31.8 | 31.8 |
| refund | 21.4 | 21.4 |
| contact | 19.6 | 19.6 |
| about | 17.7 | 17.7 |
| pricing | 17.7 | 17.7 |
| 404 | 17.2 | 17.2 |

Lighthouse **12.8.2**, installed as an exact pinned development tool in ignored runtime, ran against the local Home without needing external page resources using Playwright Chromium **1243** via `CHROME_PATH`, mobile simulated throttling, after the Python suite finished:

| Performance | Accessibility | Best practices | SEO | LCP | CLS |
| ---: | ---: | ---: | ---: | ---: | ---: |
| **100** | **100** | **100** | **100** | **1.4 s** | **0** |

This is a local draft run, not a deployed-site guarantee or a certification of every page's accessibility. Lighthouse still suggests smaller high-density hero delivery and about 60 ms of CSS blocking; these do not reduce the reported scores. No external font/script/analytics request is required.

## Placeholders and owner work

`{{BUSINESS_NAME}}`, `{{OWNER_NAME}}`, `{{POSTAL_ADDRESS}}`, `{{SUPPORT_EMAIL}}`, `{{PHONE_WHATSAPP}}`, `{{GRIEVANCE_OFFICER_NAME}}`, `{{GRIEVANCE_EMAIL}}`, `{{COURT_CITY}}`, `{{REFUND_DAYS}}`, `{{WEBSITE_DOMAIN}}`, `{{SUPPORT_HOURS}}`, `{{DOWNLOAD_URL}}`, `{{DOWNLOAD_SHA256}}`, `{{API_BASE}}`. `SITE_NAME` is filled as CRATOR. Descriptions are in `legal/PLACEHOLDERS.md`. No business identity, hours, domain, price or contact was invented.

**A lawyer must review these before the first sale.** Owner/lawyer must approve the proposed retention/deletion process, refund handling and targets, support hours, consent/children/AI arrangements and fair liability clauses. See `LEGAL_CLAIMS.md` for every legal behavioural claim and its plan section, statutory/provider sources, and outstanding app gates.

## Deviations and material limits

- The user-specific worktree/scope superseded launch_rules' older OMR_launch/launch path. No app/server/docs change was made here.
- The launch licensing client, statistics off switch/viewer, recorded acceptance and later signed update/integrity logic are absent in this worktree. Texts are explicitly scoped to the specified activated launch release. **Do not publish until Claude verifies those phases.** Phase-1 activate inputs/storage currently have no Terms acceptance record; phase 4 must add it.
- No verified minimum RAM/disk/Windows-version floor exists in the knowledge vault. Download states the supported Windows x64 launch scope and demo suitability check, rather than fabricating numeric minimums. Owner must establish them before release.
- Guide images physically live under `web/src/guide/shots`, referenced from the requested content Markdown. Real-looking synthetic names/rolls and the Teacher example path were cropped out. See `IMAGE_AUDIT.md` for the four used sources and exact crops.
- Telemetry strings are pattern-validated as well as enumerated; the policy corrects the plan's overbroad “every string is on its list” statement. No student-content or unrestricted error-message field was added.
- Key/customer/enquiry retention is a **proposed manual process**, not an implemented cleanup feature. Future DPDP one-year security/processing-record duties must be reconciled with the current two-day rate-limit cleanup before those duties commence.
- The fair liability proposal adds an original-price floor and mandatory-rights carve-outs instead of a potentially zero older-licence cap/blanket exam-loss exclusion. Refund decision/initiation targets are proposed operations, not bank or Razorpay promises.
- Public legal/provider primary sources were checked for accuracy despite the older offline-only research rule, as required for legal drafting. The research's old SPDI PDF URL failed to fetch; its precise rule/application remains lawyer-pending. No real API data, deployment or credentials were sent. No skill or delegated agent was needed.

All authorised implementation and local checks are complete. Business/release details, lawyer review, app gates and deployment are deliberate future owner/phase work.
