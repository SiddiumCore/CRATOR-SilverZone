# CRATOR static website

Requires **Node 20 or newer** (tested with Node 24.11.0). The only build dependency is **marked 18.0.14**,
exactly pinned in `package-lock.json`. No framework or animation library. Images, fonts and video are self-hosted.
The light/dark theme is saved locally. When checkout is open, typed licence details are saved in sessionStorage for retry;
payment tokens, licence keys and policy acceptance are never saved there. Unavailable storage is handled gracefully.
Every page uses `src/motion.mjs` for the menu and progressive motion; only offline activation uses `src/forms.mjs`.
The mobile header has a stable first-paint layout. An external `src/no-script.css` restores its full navigation
when JavaScript is disabled.

From the repository root:

```powershell
npm ci --prefix website --ignore-scripts --no-audit --no-fund
node website/build.mjs
node website/check-links.mjs
node --test website/test/*.test.mjs
```

The build renders legal pages from `../legal/`, shares the paper/ink layout, fingerprints assets and writes 13 pages,
including Open-source licences and the 404, to `website/dist/`. It also writes headers, redirects, speed notes,
separate licence downloads and `page-weights.json`. Owner placeholders stay visibly highlighted.
`config.json` holds 14 required placeholder values, plus filled `PRICE_INR` and `PRICE_USD`: `API_BASE` and the 13 business/release fields in `legal/PLACEHOLDERS.md`.
The API address is an origin without `/v1` or a trailing slash. Forms POST only on user action.

For the owner's live test, run `npm run build:staging --prefix website` (or
`node website/build.mjs --staging`). Config supplies `https://crator-api.eleway.in`
and `https://crator.eleway.in`; the remaining owner details and installer URL/hash
stay highlighted, with the launch-preview banner. Staging and production allow crawlers. Both emit `robots.txt` with `Allow: /` and a
`Sitemap:` line, plus `sitemap.xml` with the twelve public pages (excluding the error document).
Every page has a canonical, title and description; production configuration validation remains strict.
`SALES_OPEN` controls demo, installer and Buy links. When false they become inert buttons titled “Coming soon”, and the
checkout form cannot submit. “Talk to us to buy” opens the email/WhatsApp panel. `CHECKOUT_OPEN` independently controls
whether the two checkout pages and their assets exist; it remains **false in config.json** until the owner opens checkout.
Normal page navigation remains available. The current config has `SALES_OPEN` true.
After building staging, run the short Edge check with
`& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/check_owner_staging.py`.
It starts and stops a local preview, blocks outside requests, and checks all 13 pages
at 1366 and 390 pixels in both themes. Results and screenshots go to `.review/round4/`.

Fill the real values, then:

```powershell
node website/build.mjs --production
```

A production build fails before removing the previous output if required values are missing/unfilled, and checks HTTPS origins/download URL, email syntax and SHA-256. Config/Markdown values are escaped for HTML. The API origin is injected into CSP `connect-src`; styles/fonts/images remain self-only and inline code is forbidden. The CSP also allows the Cloudflare Web Analytics beacon from static.cloudflareinsights.com and its connection to cloudflareinsights.com; Pages injects it when the owner enables analytics. A valid production build **does not replace the lawyer/owner/release gates** in `legal/README.md` and `LEGAL_CLAIMS.md`.

Preview locally (the small Python server also applies the generated security headers and serves our 404):

```powershell
python website/preview.py --port 18788
```

Open `http://localhost:18788/`. Stop it with Ctrl+C. Use a free 18xxx port; never use 5757. JavaScript-disabled users can read every page and use the contact details instead of the forms.

## Cashfree Buy pages

`CHECKOUT_OPEN` and `CASHFREE_MODE` are required config settings. The default production checkout stays closed, with
`CASHFREE_MODE: "production"`. A closed checkout produces exactly the existing pages and site-wide CSP. When open,
`/buy/` posts customer details and build-time policy versions to `API_BASE/v1/shop/orders`. The server sets the charge.
Only after an order succeeds does the browser load Cashfree's SDK and call redirect checkout with `redirectTarget: "_self"`.
Cards, UPI and bank details are entered on Cashfree's hosted page. SDK-load retries reuse the session in memory.
`/buy/done/` reads the private order/token link and polls the status API for up to five minutes. It never loads the SDK.
Both pages carry noindex and stay out of the sitemap. The result page keeps `Referrer-Policy: no-referrer`.

Production (owner opens `CHECKOUT_OPEN` only when ready):

```powershell
node website/build.mjs --production
```

The existing `--staging` build still targets the public custom domain with production payment mode. It is distinct from
the separate sandbox **test site**. Builds other than `--test-site` refuse sandbox mode when checkout is open.

The separate test copy is `https://crator-site-staging.siddharthkandwal-work.workers.dev`; `website/config.test.json`'s
`API_BASE` is the staging licence Worker `https://crator-licence-staging.siddharthkandwal-work.workers.dev`.
Business identity and prices match production; `SALES_OPEN`/`CHECKOUT_OPEN` are true and `CASHFREE_MODE` is sandbox.
Run from `website/`:

```powershell
node build.mjs --test-site --config config.test.json
```

The test site requires sandbox mode, shows a test-payment bar on every page, emits `robots.txt` with `Disallow: /`, and
sets `X-Robots-Tag: noindex` throughout. `[env.staging]` in `wrangler.toml` names `crator-site-staging`, uses workers.dev
and an empty routes list, with no custom domain. The production Worker name, entry point and custom domain are unchanged.
Its separate entry point `src/test-site-worker.mjs` also tags generated video/range/method-error responses with noindex.
To deploy it, build as above and run `npx wrangler deploy --env staging` from `website/`, then rebuild the normal site
(`node build.mjs --staging`) so `dist/` is not left holding the test build. Do not deploy a test build using the
production environment, or a production build using the staging environment. Both environments use the current `dist/`.
The staging licence server allows exactly the test site's origin. Cashfree must whitelist the production hostname before
live checkout.

The Buy CSP replaces the inherited policy only at exact `/buy/` and `/buy/index.html` paths. It allows the SDK host plus
the selected mode's API/payment hosts; other pages retain the original policy. The two `!` lines are deliberate:
[Cloudflare header rules](https://developers.cloudflare.com/workers/static-assets/headers/) merge all matches and join
duplicate values, so inherited CSP and Referrer-Policy must be detached first. Under
[auto-trailing-slash HTML handling](https://developers.cloudflare.com/workers/static-assets/routing/advanced/html-handling/),
the directory URL serves the index and index URLs redirect; both exact spellings are covered, without matching `done/`.
`preview.py` applies the same matching, merge and detach rules to incoming paths (queries excluded).

Only Buy uses `strict-origin-when-cross-origin`: the
[Fetch Origin algorithm](https://fetch.spec.whatwg.org/#append-a-request-origin-header) makes the Origin null for a
non-CORS POST under no-referrer. For an HTTPS-to-HTTPS hosted-checkout form POST the selected policy preserves the
site origin, while the cross-origin Referer contains only that origin. An offline browser test verifies both policies
with a synthetic form POST to a mocked Cashfree hostname. This does not verify actual domain whitelisting.

Country codes are the 249 assigned ISO 3166-1 alpha-2 codes ([ISO](https://www.iso.org/obp/ui/#search)); embedded English
names use [Unicode CLDR](https://github.com/unicode-org/cldr-json) via Intl.DisplayNames at source-generation time.
The browser makes no country-lookup requests. India and the nine countries specified in the checkout brief are excluded.
Indian state names and GST codes cite the Government of India and GST e-waybill sources in `src/buy-page.mjs`.
The India GSTIN checkbox collects a legal name, optional trade name and structured address with a PIN. GSTIN checks
use the order contract's format, mod-36 checksum and chosen state's GST code; no lookup service is called. India
without the checkbox sends no invoice-detail fields. Outside India requires address line 1 and city, with optional
address line 2 and postal code. Its billing group starts with an organisation name on the invoice, required only when
the school name contains characters outside printable Latin-1; otherwise an empty name uses the school name.
The single name control follows the invoice type when switching regions, and rechecks when the school name changes.
Only the applicable, trimmed fields are sent; the checkbox and entered details are
restored from session storage for Try again, while policy acceptance must be given again.

Invoice names and addresses accept printable Latin-1, with inline English-registration/address guidance; school
and buyer names still allow other scripts. Postal codes retain their letters/numbers/spaces/hyphens format.
When paid status includes an invoice number, the order page shows it and downloads the PDF by POSTing the private
order credentials to the same API origin. A temporary Blob link saves the number with slashes replaced by hyphens;
the link and Blob URL are released afterwards. Sent e-mail wording mentions the attached GST invoice only when one exists.

Checkout checks use the existing Node tests and Python Playwright, with no new dependencies. Set a scratch output folder
outside the repository (SHOP-B uses the supplied `scratchpad/codex/shop_site` folder), then run from the repository root:

```powershell
$env:SHOP_TEST_OUT = '<approved scratch folder>'
node website/build.mjs --staging
node --test --test-concurrency=1 website/test/*.test.mjs
node website/build.mjs --test-site --config website/config.test.json
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/test/shop_browser_test.py --out $env:SHOP_TEST_OUT
node website/check-links.mjs
node website/build.mjs --staging
```

The Node suite restores the closed staging build. Its optional before-change comparison uses
`$env:SHOP_TEST_OUT/baseline-html.json` if supplied; the original SHOP-B snapshot covers all 13 pre-existing HTML pages.
The price test reads production vars from `../licensing/worker/wrangler.toml` without editing it; if the parallel server
work has not added its price vars yet, it skips with a clear message. Browser tests block all external network traffic,
mock the order/status/invoice routes and the SDK, exercise exact B2B/B2C/export bodies, invoice checks, checkbox
toggling, reload restore, live export-name requirements, server field errors and focus, private storage,
polling and clipboard behavior,
and save synthetic screenshots in the output folder. Invoice coverage verifies downloaded bytes, filename, busy/error
states, retries, cleanup and the unchanged CSP in Chromium. They detect sandbox/production mode from the built Buy page, so
the same checks can be repeated against an open production build made with a scratch config. Browser coverage includes
labels, names and keyboard order; it is not a full axe or screen-reader audit. Legal-wording assertions remain Claude's
responsibility when legal texts change; SHOP-B does not change legal sources or their app copies.

## Assets and measurements

`assets/` holds the responsive WebP screens, the hero sheet and its close-ups, `video/` (MP4 + WebM, full and phone
sizes, posters, `videos.json`), `class/` (checked sheets and report card pages), the logo, favicon, social image and
self-hosted Geist. `IMAGE_AUDIT.md` records the source and checks of every one; `LEGAL_CLAIMS.md` (W01 to W21) the
evidence for every marketing claim. Raw captures, frames and review screenshots stay in the git-ignored `.review/` and
`.test-runtime/`. The build publishes only what the manifest, `videos.json` and `src/class.json` name.

Product screens and the 32-student analysis come from the real app with synthetic data. The hero shows a static sheet in a 16:9 film slot while `FILM_READY` is false. Re-make it in this order, every app step
against the guide dev agent and Vite on test ports 18831 / 18832 (never 5757), headless:

| Step | Script (Python) | Makes |
| --- | --- | --- |
| 1 | `capture_demo.py` (CRATOR Python) | the anonymous seeded demo in `.test-runtime/visual-demo` (then start `tools/guide/dev_agent.py` and Vite) |
| 2 | `make_hero_sheet.py` (CRATOR Python) | the hero sheet, its close-ups, `src/hero-sheet.json` and the full page used below |
| 3 | `make_class.py` (CRATOR Python) | 32 synthetic students read and graded by CRATOR: `src/class.json`, `assets/class/` |
| 4 | `make_batch.py` (CRATOR Python) | 300 distinct synthetic scans for the video, their answer key and true marks |
| 5 | `measure_accuracy.py` (CRATOR Python) | `accuracy.json`: what CRATOR reads on those 300 scans against the truth |
| 6 | `make_autodetect.py` (CRATOR Python, agent running) | `src/autodetect.json`: the drawer's Auto-detect result on the hero page |
| 7 | `record_videos.py workflow designer stills` (Playwright Python, `CRATOR_PYTHON` set) | the videos, `videos.json` and the How it works screens; `--encode <name>` re-encodes from saved frames |
| 8 | `prepare_assets.py` (CRATOR Python) | the WebP screens for Features and How it works, logo and favicon |
| 9 | `make_social.py` (Playwright Python, preview running) | `assets/social.webp` from the built hero |

The workflow recording processes into "Final Exam 2026 - Hall B" and grades it; before recording it again, reset the
demo (stop the dev agent, run `tools/guide/make_copy.py`, start it again). CSS and the Web Animations API animate only
transforms and opacity; IntersectionObservers pause off-screen motion and video; reduced motion and no JavaScript show
complete static content. `speed.json` keeps the published measurements; `SPEED.md` adds the packaged TEST release
comparison from commit `e79c9e7` (`LEGAL_CLAIMS.md` C84).

## Reproduce the local browser checks

Use an isolated runtime under this ignored folder; do not edit the server's checked-in configuration:

```powershell
New-Item -ItemType Directory website/.test-runtime/worker-tools -Force
Copy-Item licensing/worker/package.json website/.test-runtime/worker-tools/package.json
Copy-Item licensing/worker/package-lock.json website/.test-runtime/worker-tools/package-lock.json
npm ci --prefix website/.test-runtime/worker-tools --ignore-scripts --no-audit --no-fund
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' website/setup_test_runtime.py
node website/build.mjs --config website/.test-runtime/config.json
$env:WRANGLER_SEND_METRICS='false'
$env:WRANGLER_HIDE_BANNER='true'
$env:WRANGLER_SEND_ERROR_REPORTS='false'
```

`setup_test_runtime.py` reuses the explicitly TEST signing fixture. It generates only development HMAC/encryption secrets, under the ignored runtime, not new production signing keys. It copies the TOML and rewrites source/migration paths to this worktree. Its SITE_ORIGIN is `http://localhost:18788`.

From `licensing/worker` initialise and start:

```powershell
npx --offline --prefix ../../website/.test-runtime/worker-tools wrangler d1 migrations apply crator-licence-dev --env dev --local --config ../../website/.test-runtime/wrangler.toml --persist-to ../../website/.test-runtime/state
npx --offline --prefix ../../website/.test-runtime/worker-tools wrangler dev --env dev --local --port 18790 --config ../../website/.test-runtime/wrangler.toml --persist-to ../../website/.test-runtime/state
```

Run the preview and `check_browser.py --site http://localhost:18838 --api http://localhost:18840 --out website/.review`
with the supplied Playwright Python, using fresh TEST Worker state and the matching site/API config.
It captures all 13 pages at 390, 768 and 1440 pixels, light/dark; checks 360 pixels and JavaScript-disabled content;
checks menu/FAQ keyboard behavior, lazy licence loading, contrast, images, focus and empty storage;
and checks free-demo download instructions and exercises the real local offline activation endpoint, signature/tamper checks, all 21 public errors and CSP attacks.
`review_artifacts.py` exercises Home in light and dark on a desktop and at 360, 390 and 430 px: the film slot, the designer, Auto-detect and all eight Analysis dialogs
with their three views, Esc and focus return, phone fit and reduced motion (69 checks, `checks.json`).
`measure_lighthouse.py` runs the existing pinned 12.8.2 setup on Home, Features and How it works. Every browser is headless.
The preview server compresses text, honours byte ranges and sends the `_headers` cache rule, as Pages does, so these
numbers match what visitors get.

Stop only the servers you started. Restore the stock preview with `node website/build.mjs`.
TEST config, secrets, D1 and tooling are ignored and are never deployment inputs. Review artifacts stay in `.review/`;
the detailed results and exact counts are in `REPORT.md`. Run the full Python suite with a short fresh TEST temp path:
long fixture paths can legitimately trip the updater's 130-character installation-root limit.

## Deploy later, with the owner (phase 8)

After business details, legal review, app gates, Worker origin/CORS, installer/hash/signing and production settings are verified:

```powershell
node website/build.mjs --production
npx wrangler pages deploy website/dist
```

**Deployment was not run in phase 7a.** Configure the Worker SITE_ORIGIN to the site's exact production origin. All hosted paths are static directories, with a real `404.html`; this is not an SPA rewrite. Hashed assets have one-year immutable caching; Pages supplies its normal HTML caching behaviour. No cache header is duplicated across wildcard matches. `_redirects` only adds the friendly `/request-demo` alias.

## Owner review, 13 October 2026

Run `npm run build`, `npm test`, `node check-links.mjs`, then (with preview.py serving port 18788)
`C:/Users/Siddh/.conda/envs/omr/python.exe website/check_owner_review.py` from the repository root.
The Edge run covers every page at desktop/phone sizes and both saved themes, the film fallback, field selection, analysis cues, purchase contacts and reduced motion. Keep build-mutating Node tests
separate from the browser run; npm test is sequential because the production-config test replaces dist.

Videos use limited-range YUV420 and BT.709 colour/primaries/transfer, with a decoder-error MP4 fallback.
`record_videos.py designer --capture-only` captures UI clips without encoding; `--encode <names>` encodes saved frames,
with two threads and below-normal priority. The retired auto-detect scene is no longer recorded or shipped.
The designer also refreshes its paper and code images. `prepare_assets.py` must preserve those regenerated families.

`RECORD_5000.ps1` stays gated by `-OwnerApproved`; its process-handle ExitCode fix is preserved.
Claude supplied the completed 5,000-scan workflow and 13 October benchmark for round 2; this review
does not run that wrapper, any recording or an all-core benchmark. Chapters and poster were checked against
the kept frames. `speed.json` publishes the median of three whole-command 5,000-copy runs on the verified
100-question sheet. The headline and hourly figure derive from that file.

`recording_timeline.py` saves every new CDP timestamp in `timeline.json` (with an incremental
`timestamps.jsonl` during capture). `--encode` rebuilds ffmpeg input from the saved timeline, validates
cadence for steady recordings, and never opens a browser. Old kept frames can recover a relative timeline
from `list.txt`; that provenance is recorded explicitly. At most three isolated gaps over 50 ms and up
to 300 ms are allowed, with p95 ≤40 ms and capture ≥29.5 fps. Adjacent long gaps fail.

Round-2 `check_owner_review.py` additionally checks the keyboard-accessible PC dialog from both links,
actual competition ranks/scores, both tile images, posters with delayed media in both motion modes,
and manual play/pause under reduced motion. Final screenshots and results are under `.review/round2/owner/`.

## Round 4: film handoff and visual review

`FILM_READY` defaults to false: the hero uses the unchanged static synthetic sheet with no animation.
Supply `assets/video/crator-film.mp4` and `assets/video/crator-film-poster.webp`, then set `FILM_READY` true.
The build validates both files before replacing a successful preview. The film is fingerprinted and
uses `preload="none"`, no autoplay and unmuted playback only after the site's keyboard-accessible play button.
It has its own play/pause control and accessible playback status. Keep the film below the static-host file limit.

The walkthrough section, chapters, shipped encodes/poster and example-run code/data/tests are retired.
Recording scripts and the historical benchmark evidence remain in the repository.
The five read tiles use real synthetic sheet crops; the name example explicitly needs optional Google AI.
Detection uses the exact `autodetect.json` image coordinates, a visible 3.6-second illustrative sweep,
eight persistent field outlines and labels, and keyboard-accessible field selection. The published 0.4-second
app detection measurement describes the real computation, independently of the illustrative scan animation.

After `npm run build:staging`, `npm test` and `node check-links.mjs`, run:

```powershell
& 'C:/Users/Siddh/.conda/envs/omr/python.exe' -B website/check_round4.py
```

Run from the repository root. The checker starts/stops an isolated local preview, blocks all outside
requests, and uses headless Edge at 1366 and 390 pixels in both saved themes. It checks all 13 documents,
all field highlights, eight students' three analysis tabs, contact links, reduced motion and search metadata.
The ready-film control uses a six-second local audio/video fixture in the browser only; it does not ship
and does not switch `FILM_READY` on. Screenshots and results stay under `.review/round4/`.
Do not rebuild dist concurrently with this browser run.
