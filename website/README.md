# CRATOR static website

Requires **Node 20 or newer** (tested with Node 24.11.0). Only one build dependency: **marked 18.0.14**, published **22 September 2026**, 17 days before this phase. Exact version and integrity are pinned in `package-lock.json`. No framework or browser dependencies; no third-party scripts/fonts/trackers, cookies or browser storage. Only the two forms load `src/forms.mjs`.

From the repository root:

```powershell
npm ci --prefix website --ignore-scripts --no-audit --no-fund
node website/build.mjs
node website/check-links.mjs
node --test website/test/*.test.mjs
```

The build renders all legal pages from `../legal/`, uses one shared semantic layout, fingerprints assets and writes 13 pages, `_headers`, `_redirects`, measurement notes and page-weight JSON to `website/dist/`. Normal builds keep unfilled owner values visibly highlighted. `config.json` holds `API_BASE`, `SITE_NAME` and every placeholder documented in `legal/PLACEHOLDERS.md`. API_BASE is an origin, without `/v1` or a trailing slash. Forms POST JSON to the configured origin; no automatic activation occurs on page load.

Fill the real values, then:

```powershell
node website/build.mjs --production
```

A production build fails before removing the previous output if required values are missing/unfilled, and checks HTTPS origins/download URL, email syntax, SHA-256 and a positive refund-window number. Config/Markdown values are escaped for HTML. The API origin is injected into CSP `connect-src`; scripts/styles/fonts/images remain self-only and inline code is forbidden. A valid production build **does not replace the lawyer/owner/release gates** in `legal/README.md` and `LEGAL_CLAIMS.md`.

Preview locally (the small Python server also applies the generated security headers and serves our 404):

```powershell
python website/preview.py --port 18788
```

Open `http://localhost:18788/`. Stop it with Ctrl+C. Use a free 18xxx port; never use 5757. JavaScript-disabled users can read every page and use the contact details instead of the forms.

## Assets and measurements

`assets/` contains optimised, metadata-free responsive WebP screenshots, logo/favicon/social preview, and their manifest. `prepare_assets.py` regenerates them with the existing conda environment's Pillow. Sources are the shots referenced in Guide content; every used source and crop is listed in `IMAGE_AUDIT.md`. `SPEED.md` and `speed.json` contain all three sample runs, hardware, worker setting and exact runner command. All output/logs of the measurement are outside the repository.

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

In another terminal, from the root, run the preview and then `check_browser.py --out <external-scratchpad>/p7a_check` with the supplied Playwright Python. Use fresh runtime state for a fresh run (the demo endpoint intentionally limits requests to five/day). It captures each page at 390×844 and 1440×900, light/dark; checks 360 px, keyboard skip/focus, images, no storage, JS-disabled content; tests actual demo success/honeypot/rate limits; creates a paid TEST key through the dev-only admin bypass; downloads the offline envelope and invokes `verify_test_licence.py` in conda Python to check its original signed bytes and reject tampering. The remaining stable API errors are rendered using explicit local response stubs, with all mappings also checked against the contract by Node tests. It also exercises same-tab QR changes.

Stop both servers when finished. Restore the normal preview with `node website/build.mjs`. TEST config, secrets, local D1 and tooling are ignored, never deployment inputs. Screenshots, Python JUnit and Lighthouse JSON live under the requested external scratchpad. The detailed results are in `REPORT.md`.

## Deploy later, with the owner (phase 8)

After business details, legal review, app gates, Worker origin/CORS, installer/hash/signing and production settings are verified:

```powershell
node website/build.mjs --production
npx wrangler pages deploy website/dist
```

**Deployment was not run in phase 7a.** Configure the Worker SITE_ORIGIN to the site's exact production origin. All hosted paths are static directories, with a real `404.html`; this is not an SPA rewrite. Hashed assets have one-year immutable caching; Pages supplies its normal HTML caching behaviour. No cache header is duplicated across wildcard matches. `_redirects` only adds the friendly `/request-demo` alias.
