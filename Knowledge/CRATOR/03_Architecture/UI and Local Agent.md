---
type: architecture
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, architecture/ui]
---

# UI and local agent

- The agent binds to loopback by default on port `5757` and serves the packaged React UI plus JSON APIs.
- Duplicate-agent startup treats an existing listener as CRATOR only when its
  health response carries the expected application ID; an unrelated service on
  port `5757` is not accepted as a healthy CRATOR instance.
- The GitHub Pages UI connects to the local agent; origin/CORS protections must retain approved local and Pages origins.
- Folder paths are selected/opened through platform adapters. Do not reintroduce Tkinter dialogs.
- The backend reports platform capabilities/default paths so the UI does not infer unsafe functionality.
- The Mac-only **Open Templates Folder** action creates/reveals the active writable templates directory. Its endpoint is unavailable on Windows.
- Windows shows configured Gemini concurrency but does not expose/edit the owner’s API key.
- Mac may expose Keychain credential setup/status without returning the stored secret.
- The landing/download surface shows two direct actions: Windows `CRATOR.zip` and clearly labeled Apple Silicon Mac `CRATOR-macOS-arm64.zip`.
- Progress cards and structured error/warning notices are the live operational
  view. The current browser does not continuously stream or buffer diagnostic
  logs. **Show recent logs** fetches one labeled tail capped at 20 total lines;
  Refresh explicitly replaces it. Backend logs remain intact because progress
  parsing and post-failure diagnosis depend on them.
- `web/dist` is the local packaged UI. `docs` is the Pages deployment and must match the same production build byte-for-byte except explicitly documented Pages-only material.

The September 17 Apple-silicon browser check confirmed no log endpoint request
while collapsed, exactly one capped request for Show and for Refresh, and no
live follow afterward. It also confirmed the Mac-only controls. Static
source/bundle inspection confirmed both download labels/URLs, and direct link
checks returned HTTP 200; the offline-card visual itself was not repeated. This
verifies the local build; it does not upload the regenerated `docs` tree to
Pages.

See [[Knowledge/CRATOR/04_Runbooks/GitHub Releases and Pages|GitHub Releases and Pages]] and [[Knowledge/CRATOR/05_Decisions/ADR-010 - Progress First UI and On Demand Logs|ADR-010]].
