---
type: runbook
status: current
platforms: [windows, macos]
last_verified: 2026-10-23
tags: [crator, runbook/cleanup]
---

# Safe cleanup

Cleanup is mandatory before a requested release build, but it is not permission to delete user data or uncertain files.

## Windows

From the repository root, with CRATOR stopped:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\agent\safe_cleanup.ps1
```

The script must resolve every target, prove it is within the workspace, refuse while port `5757` is occupied, and remove only reproducible caches/build/log artifacts plus Finder/AppleDouble transfer debris. It preserves the previous `dist/CRATOR.zip` until the replacement package is ready, all Windows and Mac release artifacts, `.app` bundles, runtimes, inputs, outputs, templates, configs, docs, samples, dependencies, and history. Cache discovery must exclude `dist`, `macos/dist`, Mac build/runtime/dependency trees, Node dependencies, virtual environments, and Git metadata; cleanup must never recurse into a verified app/package.

If the broad upstream sample suite was deliberately run, use
`-RemoveKnownTestOutputs` to remove only its deterministic `outputs/answer-key`,
`outputs/community`, and `outputs/src/tests` residue. The switch is opt-in so
the normal release cleanup cannot erase similarly named operator work by
accident.

`agent/build_with_ui.bat` must retain cleanup as step `0`. After release validation, cleanup may run again to remove reproducible residue while preserving the final ZIP.

Superseded (2026-10-23): `agent/build_with_ui.bat` is the retired 1.x build script. The 2.0 build
(`build/nuitka/build_release.ps1`) does not call this cleanup. Running it before every requested build is already an
owner rule ([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]], "Non-negotiable
working rules").

## macOS

Use the cleanup behavior documented by the current Mac build scripts. Never delete the application’s real `~/Library/Application Support/CRATOR`, Keychain credential, logs needed for diagnosis, current `.app`, or last known-good ZIP. Validate every computed recursive path before removal.

## Uncertain items

Stop and give the owner a list containing path, size, likely purpose, evidence it is generated, and deletion risk. Do not “tidy” files merely because they look old.
