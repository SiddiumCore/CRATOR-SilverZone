---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, reference/api, reference/package]
---

# API and package contracts

## API

- Bind to `127.0.0.1:5757` unless deliberately configured otherwise.
- Health includes application identity/version.
- Session start/status/stop APIs atomically reserve work and report independent tool/finalizer states.
- Updater status remains responsive during download/install work and reports `supported`/platform behavior.
- System paths/capabilities identify native defaults and platform.
- Mac template-folder endpoint opens the active writable copy; Windows returns unavailable/404.
- Credential APIs never return a secret value.

Consult generated OpenAPI/source for exact route names and payloads; do not duplicate volatile schemas here.

## Windows package

Allowed roots are `CRATOR.exe`, `CRATOR_Files/`, and `update-manifest.json`. Managed paths include launcher, runner, UI, templates, and manifest. `CRATOR_Files/gemini_config.json` is seeded/unmanaged.

## Mac package

Canonical release asset is `CRATOR-macOS-arm64.zip`, containing the complete `CRATOR.app` bundle with required symlinks/resources and a blank credential seed. Its app version/bundle identity/architecture/minimum OS must match release claims. User data remains outside the bundle.

