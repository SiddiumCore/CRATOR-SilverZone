---
type: runbook
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, runbook/github]
---

# GitHub releases and Pages

Repository: `SiddiumCore/OMR`.

The repository `.gitignore` excludes generated packages, caches, Finder metadata,
local Obsidian state, outputs, and the loose root Gemini configuration. Upload
the packaged ZIPs as Release assets; do not commit them into the source tree.

## Release procedure

1. Commit/push the exact tested source and synchronized documentation.
2. Draft a release from the intended commit with a strictly newer tag `vX.Y.Z`.
3. Upload exactly one canonical asset per platform:
   - `CRATOR.zip`
   - `CRATOR-macOS-arm64.zip`
4. Check local and uploaded sizes/digests and ensure each package reports `X.Y.Z`.
5. Publish as the latest stable release only after both intended platform assets are ready. Do not mark it draft or prerelease when publishing production.
6. Never replace bytes under an existing published version. Correct, increment, rebuild, retest, and publish a new tag.
7. Test update discovery from the previous Windows package and Mac assisted-update flow.

Additional Mac assets do not disturb the Windows updater because Windows selects the exact single asset `CRATOR.zip`.

## Pages/UI procedure

When UI source changes:

1. Run `npm run build` in `web`.
2. Remove stale hashed assets and synchronize the complete `web/dist` build into `docs`.
3. Commit all changed `docs` files together; do not upload only `index.html`.
4. Verify the two direct links resolve from the latest stable release:
   - `/releases/latest/download/CRATOR.zip`
   - `/releases/latest/download/CRATOR-macOS-arm64.zip`
5. Open Pages in a private window/hard refresh and confirm the current UI connects to the local agent.
6. Confirm the Mac label states Apple Silicon and the real minimum OS instead of attempting unreliable browser CPU inference.

Every release response to the owner must repeat these exact platform asset and Pages steps, adjusted to the chosen version.
