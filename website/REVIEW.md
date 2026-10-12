# Independent Phase 7a review

Reviewed 9 October 2026 against commit `47353d4` in **OMR_launch_web / launch-web**. Changes are uncommitted and limited to `legal/` and `website/`. The other launch worktree was not touched. No app/server/docs changes, deployment, login, production keys, package installation or real Google API request were made. External artifacts are in the requested `scratchpad/codex/p7a_review/` directory.

All **54 original behavior claims** were checked against source. `LEGAL_CLAIMS.md` retains their IDs, adds explicit evidence and pending gates, and adds C55–C58 for CORS, additional network paths, speed and accessibility. App licensing/telemetry/template/update-integrity gates are not established by a source benchmark or website licence download.

Follow-up, 9 October 2026: Claude's fairness decisions have been applied to legal-text version **2026-10-2** and the repeated website copy. See [FAIRNESS_REPORT.md](FAIRNESS_REPORT.md) for the changes and fresh checks, and C59–C77 in [LEGAL_CLAIMS.md](LEGAL_CLAIMS.md) for the new promises and pending work. The fairness table below records the original concerns; conflicting wording there describes the earlier draft.

## Wrong, incomplete or overstated wording and its fix

| Finding | Correction / evidence |
| --- | --- |
| Home promised “data never leaves the school,” despite licensing traffic, GitHub and optional Google transfers. | Hero now says sheet reading and results stay on the PC. The local-data notices describe normal sheet processing and link to all connections. Optional AI remains explicit. |
| Absolute “CRATOR servers never receive” language could include voluntary correspondence or arbitrary API inputs. | Narrowed to contents not uploaded by normal sheet-processing features; future licensing/statistics exclusion is explicitly pending. Most public outer request objects ignore extra properties; free-text enquiries can contain volunteered data. A field list is not evidence that all incoming content is safe. |
| Current app and future launch behavior were blended. | Privacy/Terms acceptance recording, daily collector, settings/viewer, local identifier hashing and signature checks are labelled planned/pending. Every relevant inventory entry retains its publication gate. No `src/licensing/` client exists in this worktree. |
| Logs were said not to be read for statistics, although no collector exists. | Current console/local-run logging has no upload path. Separate safe counters are a pending collector requirement, not a verified feature. Checked `src/log.py`, `src/events.py`, local agent log capture/tail and network calls. |
| Renewal wording implied statistics can be attached to renewal today. | Reports are sent separately by the current server contract. `public.ts renew` does not consume reports. Any later combined submission needs implementation. |
| Queuing/late demo completion omitted server deadlines. | Added the 40-day report submission limit and the completion-receipt deadline of 30 days after six-hour batch permission expires. `public.ts telemetry/seal`; expired unsealed ticket cleanup does not refund reserved scans. |
| A signed receipt was described as proving which images were read. | Server signs the supplied aggregate digest; it cannot inspect images. Revised copy assigns signed-receipt validation before evaluation to the pending app gate. No individual image-hash list is sent by this server contract. |
| Restricted report strings could be read as guaranteeing no personal content. | Policy now explains that the server checks allowed fields, text lengths and formats; it cannot identify all personal information inside them. The safe client collector is pending. Regex labels are not a finite allow-list of known safe values. |
| AI sounded like crops alone with a fresh explicit approval every time. | Disclosed image areas, field names, user hints, instructions and expected response format. Saved template AI choices may be reused by batches and template tests; users should check them before starting. `handwriting.py _payload/build_request_plan`, `handwriting_plan.py`, `agent/api.py`, `agent/app.py`. |
| Another Google network path was omitted. | The contact-reading command sends the configured contact-band crop, instructions and response format using the customer's key. Added to Privacy/Terms. `contact_info.py`, `standalone_contact.py`, `main.py --contactInfoOnly`. No real request was run. |
| Features wording implied a paid Google key is enforced. | It is recommended for student information; CRATOR does not check the account's billing status. The feature copy now distinguishes the customer's key from the recommendation. Google provider notice rechecked. |
| Update checks were said to use lab mode and signed release information today. | Current updater uses GitHub's release feed and SHA-256 digest. Signed-release verification and the named school-lab setting are pending. Current disable control is the startup `CRATOR_DISABLE_UPDATER` setting. `updater.py`, `agent/app.py`. |
| Update network disclosure omitted app version and download hosts. | Added app version in the User-Agent and GitHub release-download hosts. Current allowed domains: api.github.com, github.com, objects.githubusercontent.com and release-assets.githubusercontent.com. Local updater/launcher health checks stay on loopback. |
| “No raw IP in our application database” was broader than the code proves. | Limited to no raw connecting IP added to abuse counters or usage reports. `db.ts clientIp/checkRateLimit`, `crypto.ts hmacHex`, `public.ts telemetry`; volunteered free text is outside that guarantee. |
| Conditional administrative Sheet wording guaranteed no plain keys/student data in all exported text. | The export excludes stored licence/encryption/template keys, but customer notes and enquiry messages are free text. Added a staff-handling obligation. Sheet integration remains pending. `admin.ts exportTable`. |
| Hosting language said the website/API already run on Cloudflare. | Changed to built for/intended Cloudflare hosting, with deployment still pending. Production configuration and Access checks stay release gates. |
| Website suggested only a few sheets need review. | Removed that unmeasured quantity. It now tells users to review flagged sheets and check important results. Unflagged/ok status is not an accuracy guarantee. |
| Privacy “aim to resolve” was weaker than the other policies' one-month complaint promise. | Aligned to acknowledge within 48 hours and resolve within one month, measured in calendar time. Ordinary support still targets one to two working days. Refund decision/initiation timing is separate. |
| DPDP text gave an inferred day-level commencement date. | Uses “about May 2027”; official notification/publication arithmetic still needs owner/lawyer confirmation. The Rules themselves specify phased intervals. Also clarified immediate Board notification versus the 72-hour detailed report. |
| “Forms never store anything” needed a browser-autofill qualification. | Scripts use no persistent storage; both forms and contact fields request autocomplete off. Policy recognises user-controlled browser/password-manager history/download/autofill behavior. Activation data and its download exist in memory while the page is open. |
| Original speed copy displayed an internal sample name, a technical default and confusing review totals. | Replaced with “Measured, not estimated,” a one-page 100-question bubble sheet and two measured figures. Technical method lives in notes. Internal sample paths are replaced by descriptive placeholders in publicly served notes, while exact reproducible commands remain in `SPEED.md`. |

## Code checks and unchanged server facts

Reviewed `licensing/CONTRACT.md`, `licensing/schema/telemetry.v1.json` and all of `licensing/worker/src/` across public fields, validation, signing, key lookup/encryption, administrative export/access, counters and cleanup. Exact field groups are recorded in C04–C30. Fingerprint input requires four 32-hex-or-empty parts and at least one present; local hashing is not implemented here. Offline activation takes key/install/fp/nonce/app, no OS or VM. The nonce is checked then unused, so no replay-prevention promise was added.

This historical server review is superseded by the owner's 13 October decision: one paid PC licence for life, offline forever after one activation, and two moves per rolling year. Claude must verify the parallel app/server change after merge. The demo remains 10,000 scans or seven days, with a neutral computer-dependent allowance in Terms only. Telemetry accepts at most 31 reports per request and rejects future days or days over 40 days old.

The fixed-window rate limits match code and contract:

| Route | Limit |
| --- | --- |
| Activate | 20/hour/IP and 50/day/key |
| Renew | 30/day/install |
| Deactivate | 30/day/IP and 10/day/key |
| Demo ticket | 600/hour/key |
| Demo seal | 1,200/hour/key |
| Telemetry | 200/day/IP and 20/day/eligible installation |
| Offline activation | 20/day/IP |
| Free-demo start | 10/day/IP, including resumes; 300 new app keys per rolling day by default |

Abuse subjects and normalized key lookup use HMAC-SHA256 with the configured secret; recoverable keys use AES-256-GCM. Permissions use Ed25519. The existing production admin verifier checks host, signed Cloudflare Access token, issuer/audience/expiry and the permitted staff/service accounts; the development bypass is limited to dev/test environments. Only offline activation exposes browser CORS, matching exactly SITE_ORIGIN, with POST/OPTIONS, Content-Type and Vary:Origin. Requests with no Origin can use these endpoints; CORS is not authentication. No application Set-Cookie or credentialed browser request exists.

Cleanup is configured daily at 02:17 UTC. It removes reports before the 400-day cutoff, counters two days after their last use, and unsealed tickets older than 37 days. Deployed cron operation is pending; customer/licence/completed-seal/enquiry deletion is a proposed manual process. No automatic three-year or enquiry expiry was inferred from the database.

Network search covered `urllib`, `requests`, `http.client`, `socket`, `fetch(` and other URL/client indicators in `agent/`, `src/`, `main.py` and `web/src/`. Ordinary external product paths found are GitHub updates and the two Google crop readers, now disclosed. Frontend API/launcher/updater health calls use loopback. Developer-only training commands download public MNIST/EMNIST datasets and Google fonts; they are not imported into ordinary app reading. No additional ordinary telemetry or log-upload endpoint was found. This is a source audit, not a packet capture of a future packaged release.

## Jargon and contradictions

Removed customer-facing seat, Worker, D1, nonce, schema/enumeration and server-sealed terminology. Replaced UUID/MachineGuid/board names with built-in computer, Windows-installation and motherboard identifiers; hashes and the random installation ID are explained. Replaced computer terminology, CPU/GPU/RAM/OS with processor/graphics processor/memory/operating system, and repository/synthetic demo/vault wording with examples and verified requirements. Simplified indemnity, aggregate liability, assignment, retrospective removal and accrued obligations without changing the proposed amount, exceptions or rights. Third-party licence identifiers remain because they name actual licences, with an explanation of their notices.

The original texts already agree on 10,000/1,000 scans, seven days, 30-day online and 365-day offline limits, two rolling-year moves, the refund placeholder, electronic delivery and separate support/complaint/refund periods. Fixed the stronger-versus-target complaint wording and the hero's contradiction with disclosed outgoing data. No remaining numeric contradiction was found. Business identities, refund days, contacts, support hours, court city, download/domain/hash and API origin remain owner placeholders.

## Potential one-sided terms for Claude and the lawyer

These are review flags, not conclusions that a court will invalidate a term. The legal substance was left for Claude to decide.

| Clause | Fairness concern |
| --- | --- |
| Terms 3–4 | Every deactivation spends one of two moves, including hardware failure/reinstallation cases. Support relief is discretionary and has no defined criteria or deadline. Consider whether a paid school could be blocked from using its licence unfairly. |
| Terms 5 / Privacy statistics | Mandatory demo statistics include detailed computer/use information and cannot be switched off. Review necessity, clear choice and the validity of bundled consent rather than treating use of a demo as automatic valid consent. |
| Terms 5 | Interrupted/unsealed batches keep all reserved scans; after the receipt deadline there is no automatic refund of unused counts. Review relief for a service outage or interrupted run outside the customer's control. |
| Terms 7 | Copying/modification/reverse-engineering/circumvention and key-sharing restrictions are broad. Statutory exceptions and component licences are preserved; check that those exceptions remain meaningful in practice. |
| Terms 14 | Installing an uncovered paid update can prevent new reading despite an otherwise valid licence. Review notice, informed choice and practical access to a covered version before imposing that consequence. |
| Terms 15–16 | Mandatory customer checking, recognition disclaimers and the ordinary-claim cap can place substantial examination risk on a school. The original-price floor, reasonable-care promise, proportional causation and mandatory-rights/fraud/gross-negligence exceptions improve balance but do not settle fairness. No blanket exam-loss exclusion was added. |
| Terms 18 | “Normally” 15 days to cure, immediate urgent suspension and paused keys leave discretion with the supplier. Review what counts as urgent abuse, the appeal/review timeline and restoration after a wrong clock/PC diagnosis. |
| Terms 19–21 | New terms for continued newly affected rights, chosen-city courts and business-transfer assignment may disadvantage a school. Existing no-retroactive-deprivation, competent-jurisdiction/consumer-remedy and obligation-preservation limits should be checked against the actual business. |
| Refund delivery/window | The window starts when a key is made available rather than when it is first usable. Review bounced/unretrievable delivery and delayed activation. Existing resend, non-delivery, defect and mandatory-remedy protections remain. |

Also pending: the no-student-data boundary changes if support ever accepts sheets/remote access; Google adult-use/service restrictions must be assessed for school use; retention/deletion, incident handling and response promises need an operating process. Google's paid-account recommendation is not a legal approval for every student-data transfer.

The fairness framework comes from the supplied `future.md` §5.5; [Consumer Protection Act 2019, official India Code](https://www.indiacode.nic.in/bitstream/123456789/15256/5/A2019-35.pdf) identifies unfair-contract conditions in section 2(46). The PDF fetch failed during this review; the primary search excerpt was available, so this report does not add a new case-law conclusion. Provider/law wording was rechecked against [Google Gemini terms](https://ai.google.dev/gemini-api/terms), the [SPDI Gazette text in WIPO Lex](https://www.wipo.int/wipolex/en/text/494931) (rule 5(9) one-month grievance period), and the [official DPDP Rules Gazette](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf). No day-level commencement ruling was inferred. These limited public primary-source reads were required for legal accuracy despite the older offline-only rule; no real API data was sent.

## Speed and exact commands

The repository probe checked **29 images across 17 existing templates**: 16 ok, 10 review, 3 error. The selected one-page 100-question bubble sheet reads cleanly. Six timed runs each returned 300 ok, zero review/error. Measured on Intel i7-14700K, 20 physical cores, 28 logical processors:

| Setting | Median whole-command sheets/min | Published floor |
| --- | ---: | ---: |
| Default 18 workers, 9 processes × 2 threads | 8,942.672995 | **8,942** |
| Four workers, 2 processes × 2 threads, same PC | 6,002.015077 | **6,002** |

The school-PC figure is explicitly a reduced-worker comparison on this PC, not a measurement of a separate typical school computer. Repeated images/cache and the exclusion of scanning/review/handwriting/grading limit extrapolation. No flag/threshold/template was edited to obtain an ok result. `SPEED.md` has all six reading and whole-command times.

From the repository root, replacing `<review-folder>` with the external `scratchpad/codex/p7a_review` path:

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<review-folder>/probe' --probe-samples
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<review-folder>/speed-default' --sample samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg --template samples/sample3/colored-thick-sheet/template.json
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<review-folder>/speed-four' --sample samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg --template samples/sample3/colored-thick-sheet/template.json --workers 4
```

The helper runs the existing `tools.bench_speed.run_once` timer. Each command is `main.py -i <300 copies> --outputDir <round-N> --template <original template> --generic --numThreads <18 or 4> --formats csv,xlsx --resourceConfig templates/config.json`, using absolute paths and the repository root as cwd. All three runs determine the median. Outputs are outside the repository.

## Security, accessibility and validation

CSP remains default-none with scripts/styles/images/fonts self only. Only connect-src also permits the configured API origin. No inline page scripts/styles or third-party assets are needed. Browser attacks confirmed blocking inline script, inline style, third-party script and fetch, plus API-origin script and image. Normal forms work under that same policy. The policy also blocks framing, objects, base changes, native form navigation and service workers.

Both forms have no script persistence or cookies, disable autofill requests, expose errors through existing polite/atomic status regions and retain normal keyboard order. Empty live regions now stay in the accessibility tree instead of using display:none. Browser checks confirm initial/malformed/same-tab activation handling, fragment removal before parsing, cleaned back/forward entries, no automatic submission and only five visible key characters. Downloads use memory-backed blobs; original sensitive links and user-controlled browser behavior remain qualified. No manual NVDA/JAWS speech test was performed; status semantics were checked in Chromium's accessibility tree.

Features headings previously skipped from H1 to H3; now H2 is used directly under its H1. The shared homepage cards retain H3 under H2. All 13 pages have one H1, no heading-level jump, image alt attributes and labelled inputs. Images load and the nav has no overlap. Input boundaries were too faint for reliable 3:1 control contrast; strengthened only control borders in both themes.

| Measured pair | Light | Dark | Required ratio |
| --- | ---: | ---: | ---: |
| Body text/background | 16.340 | 15.538 | 4.5 |
| Muted text/background | 7.998 | 9.751 | 4.5 |
| Links/surface | 7.580 | 9.982 | 4.5 |
| Button text/button | 5.487 | 7.061 | 4.5 |
| Placeholder text/background | 7.514 | 10.016 | 4.5 |
| Input border/surface | 3.754 | 3.589 | 3 |
| Focus/background | 8.025 | 10.744 | 3 |

Ratios use WCAG relative luminance and `(lighter+0.05)/(darker+0.05)` from actual browser theme colors. This is a representative calculation, not full accessibility certification.

| Command / check | Result |
| --- | --- |
| `node website/build.mjs` | 13 pages built; stock preview placeholders retained. |
| `node website/check-links.mjs` | 265 internal references across 13 pages, zero broken. |
| `npm --prefix website test` | 9 passed, zero failed, including the new six-run speed provenance check; production guards/escaping/CSP and all 20 stable public error mappings retained. |
| Supplied Playwright Python, `website/check_browser.py --out <review-folder>` | 52 full-page screenshots plus 52 viewport counterparts, 13 pages × two sizes × light/dark. 52 layout checks, no failed images/overflow/nav overlap/unexpected console or JS error; 13 pages at 360 px and 13 without JS. |
| Actual local Worker forms | Demo success persists; honeypot creates no enquiry; sixth request is 429. Paid TEST key downloads CRATOR.licence; Python verifies Ed25519 original bytes, installation/year expiry and tamper rejection. All 20 offline errors are rendered with explicit local stubs. |
| Browser security/accessibility additions | Six CSP attack cases blocked; history, no automatic POST, labels/headings, skip focus, demo field tab order, empty/live status accessibility and 14 contrast ratios passed. |
| Lighthouse 12.8.2, mobile, local Playwright Chromium | Performance 100, Accessibility 100, Best Practices 100, SEO 100; LCP 1.3 s, CLS 0. Local preview result, not a deployment guarantee. |
| First full Python suite | 1 failed, 1,038 passed, 1 skipped, 2 xfailed, 263.54 s. Unchanged `tests/test_drawer_olympiad.py::test_performance_budget`: 609 ms versus 400 ms limit, measured other load 3%. |
| Isolated performance retry | 1 passed, 2.52 s, no app/test change. |
| Final full Python suite, browser servers stopped | **1,039 passed, 1 skipped, 2 xfailed**, 1,042 total, **214.11 s**. No code/test changes outside this review's allowed folders. |
| Restored stock preview | 78 page/theme/width checks across all 13 pages at 360/390/1440 px, light/dark; six speed-section screenshots. Both displayed figures and the new eyebrow verified; no internal sample name/default worker count in the speed section. |
| CRLF-aware diff check | `git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check`; speed.json retains its original CRLF, other changed text retains LF. |

Full-suite command uses the CRATOR Python, `-m pytest -q -o addopts=--capture=fd`, an ignored website cache/temp directory and external JUnit output. The second run uses `pytest-final.xml`; the first and isolated retry are preserved separately. Runtime setup/migrations/Worker files and secrets are confined to ignored `website/.test-runtime/`. Existing TEST signing fixtures only. Server processes and their children were stopped; ports 18788 and 18790 checked free after each browser run.

Artifacts include `browser-results.json`, the 104 page screenshots, form screenshots, viewport contact sheets, `lighthouse-mobile.json`, JUnit files and the three speed/probe directories in the external review folder. `REPORT.md` points here and marks its older figures historical. Do not publish before owner placeholders, operational processes, app gates and lawyer review are complete.

## Changed files

- `legal/privacy.md` — corrected and simplified current/pending data flows, AI/update disclosure, server limits, retention/security and complaint wording.
- `legal/terms.md` — clarified existing update/AI behavior, future acceptance, receipt deadline and plain-language licence terms; proposed legal limits preserved.
- `legal/refund.md` — plain-language cancellation and rights wording; delivery/window/remedies unchanged.
- `legal/contact.md` — clearer credential and calendar-deadline wording; contact placeholders unchanged.
- `website/LEGAL_CLAIMS.md` — checked evidence and pending status for all original claims, plus four new audit entries and verified statutory-source note.
- `website/build.mjs` — short honest speed copy, four-worker figure, simpler customer copy, heading order, autofill controls and public measurement-note filename masking.
- `website/src/forms.mjs` — replaced the customer-visible “seat” error with deactivating a previous PC.
- `website/src/site.css` — persistent empty live regions, stronger input borders and consistent feature-heading sizing.
- `website/measure_speed.py` — repository-sheet probe, selected sheet/template and explicit worker-count support.
- `website/speed.json` — both three-run measurements and the plain sheet description, preserving CRLF.
- `website/SPEED.md` — all new timings, exact commands, clean-reading evidence and extrapolation limits.
- `website/check_browser.py` — heading/label, contrast, keyboard, accessibility-tree, browser history and deliberate CSP checks.
- `website/test/build.test.mjs` — measurement-provenance and same-sheet/four-worker consistency check.
- `website/REPORT.md` — points to this independent review and labels the prior handoff/results historical.
- `website/REVIEW.md` — this complete corrections, fairness and validation handoff.

Final check commands, with `<review-folder>` expanded to the requested external path:

```powershell
node website/build.mjs
node website/check-links.mjs
npm --prefix website test
& 'C:\Users\Siddh\AppData\Local\Temp\claude\d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR\c5a55591-4a37-4fb2-b911-35d9d12f0e9a\scratchpad\pwvenv\Scripts\python.exe' -B website/check_browser.py --out '<review-folder>'
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -m pytest -q -o addopts=--capture=fd -o cache_dir=website/.test-runtime/pytest-cache --basetemp=website/.test-runtime/pytest-temp-final --junitxml='<review-folder>/pytest-final.xml'
git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check
```

The browser command requires the two local servers/configuration described in `README.md`. This review started them from `website/.test-runtime/` using the existing pinned Wrangler executable and a fresh `state-review-final` directory, then stopped the process trees in a finally block. The final generated website was restored with the normal placeholder config. All work remains uncommitted.
