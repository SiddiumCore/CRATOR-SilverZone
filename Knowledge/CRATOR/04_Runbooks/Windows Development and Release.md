---
type: runbook
status: current
platforms: [windows]
last_verified: 2026-09-17
tags: [crator, runbook/windows]
---

# Windows development and release

## Source work

Use the `omr` Conda environment. Run focused tests for every touched subsystem, compile `agent` and `src`, load the production template, and build the UI when TypeScript/CSS changes. Do not package unless the owner explicitly requests it.

## Requested release sequence

1. Check the public latest stable release and choose a strictly newer `X.Y.Z` in `agent/version.py`.
2. Run [[Knowledge/CRATOR/04_Runbooks/Safe Cleanup|Safe Cleanup]].
3. Run [[Knowledge/CRATOR/04_Runbooks/Test and Release Gates|Test and Release Gates]].
4. Confirm root Gemini config is configured without displaying its value; confirm the example config remains blank.
5. Build from the repository root:

   ```powershell
   .\agent\build_with_ui.bat
   ```

6. Audit exact ZIP roots, manifest, version, managed/seeded paths, templates, UI, and forbidden content.
7. Smoke-test the actual archive:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\agent\smoke_release.ps1 -ZipPath .\dist\CRATOR.zip -ExpectedVersion X.Y.Z
   powershell -NoProfile -ExecutionPolicy Bypass -File .\agent\smoke_omr_release.ps1 -ZipPath .\dist\CRATOR.zip -InputPath .\inputs
   ```

8. Record exact bytes, SHA-256, test evidence, and package layout in [[Current_Progress]].
9. Run bounded cleanup again after validation while preserving the final ZIP.
10. Follow [[Knowledge/CRATOR/04_Runbooks/GitHub Releases and Pages|GitHub Releases and Pages]].

The canonical ZIP contains `CRATOR.exe`, `CRATOR_Files/`, and `update-manifest.json`. Do not distribute loose executables as a substitute.

