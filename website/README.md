# CRATOR static website

Requires **Node 20 or newer** (tested with Node 24.11.0). The only build dependency is **marked 18.0.14**,
exactly pinned in `package-lock.json`. No framework, animation library, third-party requests, cookies or browser storage.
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
`config.json` holds the 14 required values: `API_BASE` and the 13 business/release fields in `legal/PLACEHOLDERS.md`.
The API address is an origin without `/v1` or a trailing slash. Forms POST only on user action.

Fill the real values, then:

```powershell
node website/build.mjs --production
```

A production build fails before removing the previous output if required values are missing/unfilled, and checks HTTPS origins/download URL, email syntax, SHA-256 and a positive refund-window number. Config/Markdown values are escaped for HTML. The API origin is injected into CSP `connect-src`; styles/fonts/images remain self-only and inline code is forbidden. The CSP also allows the Cloudflare Web Analytics beacon from static.cloudflareinsights.com and its connection to cloudflareinsights.com; Pages injects it when the owner enables analytics. A valid production build **does not replace the lawyer/owner/release gates** in `legal/README.md` and `LEGAL_CLAIMS.md`.

Preview locally (the small Python server also applies the generated security headers and serves our 404):

```powershell
python website/preview.py --port 18788
```

Open `http://localhost:18788/`. Stop it with Ctrl+C. Use a free 18xxx port; never use 5757. JavaScript-disabled users can read every page and use the contact details instead of the forms.

## Assets and measurements

`assets/` holds the responsive WebP screens, the hero sheet and its close-ups, `video/` (MP4 + WebM, full and phone
sizes, posters, `videos.json`), `class/` (checked sheets and report card pages), the logo, favicon, social image and
self-hosted Geist. `IMAGE_AUDIT.md` records the source and checks of every one; `LEGAL_CLAIMS.md` (W01 to W17) the
evidence for every marketing claim. Raw captures, frames and review screenshots stay in the git-ignored `.review/` and
`.test-runtime/`. The build publishes only what the manifest, `videos.json` and `src/class.json` name.

Everything on Home comes from the real app and engine with synthetic data. Re-make it in this order, every app step
against the guide dev agent and Vite on test ports 18831 / 18832 (never 5757), headless:

| Step | Script (Python) | Makes |
| --- | --- | --- |
| 1 | `capture_demo.py` (CRATOR Python) | the anonymous seeded demo in `.test-runtime/visual-demo` (then start `tools/guide/dev_agent.py` and Vite) |
| 2 | `make_hero_sheet.py` (CRATOR Python) | the hero sheet, its close-ups, `src/hero-sheet.json` and the full page used below |
| 3 | `make_class.py` (CRATOR Python) | 32 synthetic students read and graded by CRATOR: `src/class.json`, `assets/class/` |
| 4 | `make_batch.py` (CRATOR Python) | 300 distinct synthetic scans for the video, their answer key and true marks |
| 5 | `measure_accuracy.py` (CRATOR Python) | `accuracy.json`: what CRATOR reads on those 300 scans against the truth |
| 6 | `make_autodetect.py` (CRATOR Python, agent running) | `src/autodetect.json`: the drawer's Auto-detect result on the hero page |
| 7 | `record_videos.py workflow designer autodetect stills` (Playwright Python, `CRATOR_PYTHON` set) | the videos, `videos.json` and the How it works screens; `--encode <name>` re-encodes from saved frames |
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
`review_artifacts.py` exercises Home in light and dark on a desktop and at 360, 390 and 430 px: the hero run (frames
saved) and its final ranking, a chapter jump, every designer tab, Auto-detect and its clip, all eight Analysis dialogs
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
