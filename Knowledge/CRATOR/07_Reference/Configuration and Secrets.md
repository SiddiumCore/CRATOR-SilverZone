---
type: reference
status: current
platforms: [windows, macos]
last_verified: 2026-10-04
tags: [crator, reference/config, security]
---

# Configuration and secrets

## Windows

- Development reads root `gemini_config.json`; package reads `CRATOR_Files/gemini_config.json`.
- Key lookup order: `GEMINI_API_KEY` / `GOOGLE_API_KEY` environment variable,
  then `gemini_config.json`, then the Windows Credential Manager entry
  `CRATOR/GeminiAPIKey`. The file is read each time handwriting is read, so a
  replaced file needs no restart.
- Owner authorizes including the real current config in each fresh Windows ZIP.
- Manifest treats it as seeded/unmanaged, so automatic updates preserve the installed file.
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

- Package seed is exactly `{"gemini_api_key": ""}`; pre-build and post-build
  verification reject any other schema.
- Environment credential has highest priority; the login Keychain is native managed storage; if neither is configured, Gemini remains disabled.
- macOS never reads the Windows root/package `gemini_config.json` as a credential fallback; `GET /gemini/settings` returns `configPath: null`.
- User data (templates, drafts, design assets, print lists, run registry) lives in `~/Library/Application Support/CRATOR/UserData`; **Open folder** opens its `templates` folder in Finder through the same cross-platform route.
- Application Support resources are external to the app bundle. Keychain CRUD passed locally; a cross-ad-hoc replacement retained the item but waited for authorization. Seamless access after replacement of the final Developer-ID-signed/notarized app remains a release acceptance test.

## Universal rules

- Never print, log, quote, embed in notes, or expose secret values through APIs.
- The agent passes the Gemini key to the handwriting worker only in the `GEMINI_API_KEY` environment variable, never in command-line arguments.
- Guide screenshots and demo data are synthetic; never capture a real batch or the real `%APPDATA%\CRATOR` ([[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]]).
- Verification may compare presence/length or safe digest equality internally without displaying the value.
- Never copy a credential from an incoming snapshot or Windows package into the Mac bundle.
- Do not embed a GitHub personal access token; release checks use the public feed unless a future authenticated service is deliberately designed.
