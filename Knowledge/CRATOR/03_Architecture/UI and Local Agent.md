---
type: architecture
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-04
tags: [crator, architecture/ui]
---

# UI and local agent

- The agent binds to loopback by default on port `5757` and serves the packaged React UI plus JSON APIs: the session/updater routes in `agent/app.py` and the generic routers `agent/api.py` (`/api`: templates, calibration, runs, handwriting, jobs, folder picker), `agent/api_drawer.py` (`/api/drawer`), `agent/api_eval.py` (`/api/eval`) and `agent/api_design.py` (`/api/design`, `/api/print`). Route list: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
- The UI is a hash-routed React app with seven sidebar entries (Process, Results, Evaluate, Templates; under "More": Guide, Tools, Settings). The **Guide** (`#/guide`) is a lazily loaded chunk; F1 opens the current screen's chapter (captured before the browser's own F1 handler), and in the editors and an open Evaluate batch the Guide opens in a new tab so unsaved work stays ([[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]]).
- A dropped agent connection shows a reconnecting overlay; the app is never unmounted, so unsaved editor and Evaluate work survives. Development switches (loopback only): `?agent=<port>` and `CRATOR_DEV_ORIGINS`.
- Duplicate-agent startup treats an existing listener as CRATOR only when its
  health response carries the expected application ID; an unrelated service on
  port `5757` is not accepted as a healthy CRATOR instance.
- The GitHub Pages UI connects to the local agent; origin/CORS protections must retain approved local and Pages origins.
- Folder paths are selected/opened through platform adapters. Do not reintroduce Tkinter dialogs.
- The backend reports platform capabilities/default paths so the UI does not infer unsafe functionality.
- **Open folder** on the Templates and Settings screens calls the cross-platform `POST /api/templates/open-user-folder`, which creates and opens the user templates folder (Explorer or Finder). The legacy Mac-only `POST /templates/open_folder` (seeded writable `templates/`, 404 on Windows) still exists but the UI no longer calls it.
- Windows Settings shows whether a key is configured, its source and the path of the `gemini_config.json` it reads (`GET /gemini/settings` → `configPath`), with the instruction to replace that file; it never shows or edits the key. Gemini concurrency is a processing default.
- Mac Settings offers Keychain add/replace/remove and status without returning the stored secret; `configPath` is `null` there.
- The landing/download surface shows two direct actions: Windows `CRATOR.zip` and clearly labeled Apple Silicon Mac `CRATOR-macOS-arm64.zip`.
- Progress cards and structured error/warning notices are the live operational
  view. The current browser does not continuously stream or buffer diagnostic
  logs. **Show recent logs** fetches one labeled tail capped at 20 total lines;
  Refresh explicitly replaces it. Backend logs remain intact because progress
  parsing and post-failure diagnosis depend on them.
- `web/dist` is the local packaged UI. `docs` is the Pages deployment and must match the same production build byte-for-byte except explicitly documented Pages-only material.

The September 17 Apple-silicon browser check (before the generic UI, which is
pending Mac verification in [[mac_updates]]) confirmed no log endpoint request
while collapsed, exactly one capped request for Show and for Refresh, and no
live follow afterward. It also confirmed the Mac-only controls. Static
source/bundle inspection confirmed both download labels/URLs, and direct link
checks returned HTTP 200; the offline-card visual itself was not repeated. This
verifies the local build; it does not upload the regenerated `docs` tree to
Pages.

See [[Knowledge/CRATOR/04_Runbooks/GitHub Releases and Pages|GitHub Releases and Pages]] and [[Knowledge/CRATOR/05_Decisions/ADR-010 - Progress First UI and On Demand Logs|ADR-010]].
