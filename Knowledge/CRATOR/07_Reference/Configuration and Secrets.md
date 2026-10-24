---
type: reference
status: current
platforms: [windows, macos]
last_verified: 2026-10-23
tags: [crator, reference/config, security]
---

# Configuration and secrets

## Windows

- Development reads root `gemini_config.json`; an installed 2.0 copy reads `%APPDATA%\CRATOR\settings\gemini_config.json`
  (copied once from an older installed copy's file, else created blank; ADR-026).
- Key lookup order: `GEMINI_API_KEY` / `GOOGLE_API_KEY` environment variable,
  then `gemini_config.json`, then the Windows Credential Manager entry
  `CRATOR/GeminiAPIKey`. The file is read each time handwriting is read, so a
  replaced file needs no restart.
- No package contains a key (owner, 17 October 2026; the build, installer builder and updater refuse a
  `gemini_config.json`): customers add their own. Updates never touch the settings file.
- Example config stays blank.
- Settings shows configuration state, source and the path of the file it reads
  (`GET /gemini/settings` → `configPath`), with "replace the file" guidance; it
  has no key-edit controls and never shows the key. Gemini concurrency is a
  processing default.
- The user templates folder is `%APPDATA%\CRATOR\templates` (`CRATOR_USER_DATA`
  overrides the user-data root); **Open folder** opens it through
  `POST /api/templates/open-user-folder`.
- PC-bound and bulky Windows data uses `%LOCALAPPDATA%\CRATOR`: licence state and usage,
  update staging/status/preferences/receipts, work folders, logs, cache and recent runs.
  `CRATOR_LOCAL_DATA` overrides that root, followed by `CRATOR_USER_DATA`. Templates,
  drafts, design assets, print data and settings stay in Roaming. Recent runs are copied
  once from the old Roaming file if missing locally; the old file and absolute paths stay.

## macOS

- 2.0 Mac app: ships **no** Gemini file at all (the payload check refuses one). The AI key comes from the
  environment, else the login Keychain item `CRATOR/GeminiAPIKey` (Settings → AI handwriting). The licence key is
  the Keychain item `CRATOR/Licence`, written through `/usr/bin/security` so app updates never re-ask for it.
- The release key `rel-2026a.pem` (passphrase-protected) sits only on the owner's computers
  (`Documents/CRATOR-secrets/release-keys/`); the passphrase is typed only into the signing command.
- Tests and TEST builds never touch the real Keychain: `macos/run_tests.sh` and the gates use a stand-in.
- Environment credential has highest priority; the login Keychain is native managed storage; if neither is configured, Gemini remains disabled.
- macOS never reads the Windows root/package `gemini_config.json` as a credential fallback; `GET /gemini/settings` returns `configPath: null`.
- User data (templates, drafts, design assets, print lists, run registry) lives in `~/Library/Application Support/CRATOR/UserData`; **Open folder** opens its `templates` folder in Finder through the same cross-platform route.
- Nothing is written inside the app. An AI key saved in the Keychain by an older CRATOR may ask once
  ("Always Allow") after the app is replaced, until the app has a stable Developer ID signature.

## Universal rules

- Never print, log, quote, embed in notes, or expose secret values through APIs.
- The agent passes the Gemini key to the handwriting worker only in the `GEMINI_API_KEY` environment variable, never in command-line arguments.
- Guide screenshots and demo data are synthetic; never capture a real batch or the real `%APPDATA%\CRATOR` ([[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]]).
- Verification may compare presence/length or safe digest equality internally without displaying the value.
- Never copy a credential from an incoming snapshot or Windows package into the Mac bundle.
- Do not embed a GitHub personal access token; release checks use the public feed unless a future authenticated service is deliberately designed.

## Where every credential lives (names and locations only)

Recorded 23 October 2026 from the code, the Worker and Sheet READMEs and the owner's secrets folder listing (file
names only; no file was opened). Never open, print or copy these values.

| Credential | Location or variable name |
| --- | --- |
| Release signing keys `rel-2026a`, `rel-2026b` (passphrase-protected) | Windows `C:\Users\Siddh\Documents\CRATOR-secrets\release-keys\`; Mac `~/Documents/CRATOR-secrets/release-keys/`. The passphrase is typed only into `Publish-CRATOR.ps1` or `macos/release/sign_release.sh`. |
| Other owner files in that folder | `C:\Users\Siddh\Documents\CRATOR-secrets\worker-secrets.json`, `spare-licence-key.json`, `public-keys.txt`: the owner's offline copies; their exact contents are not documented, do not open them |
| Licence Worker secrets (Cloudflare; set with `wrangler secret`, separately per environment) | `SIGNING_KEYS`, `KEY_PEPPER`, `KEY_ENC_KEY` (production and staging have different values; staging signs with `stg-2026a`) |
| Shop secrets (Cloudflare) | `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY`, `RESEND_API_KEY`. Sandbox Cashfree values are set on `--env staging`; the production state is an [[Knowledge/CRATOR/01_Current/Open Questions\|open question]]. |
| Names-only inventory for the deployment checker | `licensing/worker/secret-names.production.json` (git-ignored; output of `wrangler secret list`) |
| Local development and TEST Worker secrets | `licensing/worker/.dev.vars.dev`, `.dev.vars.test` (git-ignored). The keys under `tests/fixtures/licensing/` are public TEST fixtures. |
| Admin protection | Cloudflare Access with the owner's Google login (OAuth client in his Google Cloud project); Worker vars `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, `ADMIN_EMAILS`, `EXPORT_CLIENT_IDS` (not secret) |
| Sheet export service token | Apps Script **Script properties** `CF-Access-Client-Id` and `CF-Access-Client-Secret` (`licensing/sheets/README.md`) |
| Licence key on a customer PC | Windows: DPAPI-protected (`CryptProtectData`) in `%LOCALAPPDATA%\CRATOR\licence\state.json` (`licenceKey`), lease in `licence\lease.json`. Mac: Keychain item `CRATOR/Licence`. (`src/licensing/store.py`, `manager.py`) |
| Model decryption key | Written into the release payload by the build (`tools/write_build_info.py --model-key`); source keeps `MODEL_KEY = None` |
| Gemini key | See "Windows" and "macOS" above; in development the git-ignored root `gemini_config.json`, or `GEMINI_API_KEY` for one command |
| Logins on the owner's PC | GitHub CLI `gh` (keyring, account `SiddiumCore`), Wrangler (Cloudflare), Codex (ChatGPT, `~/.codex`) |
