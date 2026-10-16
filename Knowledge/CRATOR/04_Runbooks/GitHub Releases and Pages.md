---
type: runbook
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-16
tags: [crator, runbook/github]
---

# GitHub releases and Pages

## Since 2.0 (October 2026)

- **Source and sync:** the private repository `https://github.com/SiddiumCore/OMR` holds the whole project
  (default branch `launch`; all branches pushed 16 October 2026). Both computers work in `OMR_launch` and pull/push
  it. Its old `main` (a `docs/` folder only, GitHub Pages off) and its v1.0.0–v1.1.2 releases are history: leave them.
  Build outputs are shared between the computers as release files in this private repository, never committed.
- **Public downloads:** the public `SiddiumCore/CRATOR-releases`, one release per version with the Windows
  installer and ZIP, the Mac ZIP and its stable alias `CRATOR-macOS-arm64.zip`, the `.sha256` files and the
  signed `release.json`(+`.sig`) that every installed CRATOR checks. Windows: `build/nuitka/README.md`
  (`Publish-CRATOR.ps1`); Mac: `macos/PACKAGING.md`. Adding the Mac files to an already published version
  replaces only its `release.json`/`.sig` with the re-signed two-platform feed (Windows entry byte for byte);
  this is possible only while that release is not immutable.

The 1.x procedure below is kept for reference.

## 1.x (until 1.1.2)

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
