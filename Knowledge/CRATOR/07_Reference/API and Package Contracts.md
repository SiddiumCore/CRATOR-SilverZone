---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-04
tags: [crator, reference/api, reference/package]
---

# API and package contracts

## API

- Bind to `127.0.0.1:5757` unless deliberately configured otherwise.
- Health includes application identity/version.
- Session start/status/stop APIs atomically reserve work and report independent tool/finalizer states.
- Updater status remains responsive during download/install work and reports `supported`/platform behavior.
- System paths/capabilities identify native defaults and platform.
- **Open folder** in the UI (Templates and Settings) uses the cross-platform
  `POST /api/templates/open-user-folder`: it creates and opens the user
  templates folder (Explorer/Finder) and returns its path. The legacy Mac-only
  `POST /templates/open_folder` opens the active writable seeded copy and
  returns 404 on Windows; it is kept but no longer called by the UI.
- Credential APIs never return a secret value. `GET /gemini/settings` returns
  `configured`, `source`, `model` and `configPath` (Windows: path of the
  `gemini_config.json` it reads, shown in Settings; macOS: `null`).
- Generic routers (`/api`, `/api/drawer`, `/api/eval`, `/api/design`,
  `/api/print`) act only on results folders in the run registry and open only
  files the agent recorded (graded files, print PDFs of this session). Route
  list: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
- Downloads whose names come from user data send an ASCII `filename` plus RFC
  6266 `filename*=UTF-8''…`.

Consult generated OpenAPI/source for exact payloads; do not duplicate volatile schemas here.

## Windows package

2.0: the ZIP roots are exactly `CRATOR.exe` (the stable launcher), `versions/<version>-<build>/` (the payload with
its signed integrity inventory) and `update-manifest.json` (schema 2); the installer writes `current.json`. No
package contains a `gemini_config.json` ([[Knowledge/CRATOR/03_Architecture/Release Build|Release Build]]). The 1.x
roots were `CRATOR.exe`, `CRATOR_Files/` and `update-manifest.json`, with a seeded key file.

## Mac package

Canonical release asset is `CRATOR-macOS-arm64.zip`, containing the complete `CRATOR.app` bundle with required symlinks/resources and a blank credential seed. Its app version/bundle identity/architecture/minimum OS must match release claims. User data remains outside the bundle.

