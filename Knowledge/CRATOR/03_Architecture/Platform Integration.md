---
type: architecture
status: current
platforms: [windows, macos]
last_verified: 2026-10-04
tags: [crator, architecture/platform]
---

# Platform integration

## Shared layer

`agent/`, `src/`, templates, React source, and API contracts are canonical shared code. Finder metadata filtering, cancellation, deterministic outputs, atomic publication, lazy Matplotlib, and platform-aware capabilities belong here when behavior affects both builds.

## Windows adapter

- `CRATOR.exe` launches the agent/UI; `CRATORRunner.exe` performs worker operations.
- Native packaged resources live in `CRATOR_Files` beside the launcher.
- Access export uses the existing Windows/ACE mechanism.
- Fresh-package Gemini config is seeded; installed config is preserved by updates.
- Automatic updater replaces only manifest-managed paths.

## macOS adapter

- `macos/launcher.py` owns app startup and frozen `--crator-worker` dispatch.
- `macos/platform.py` owns Finder pick/open and Security.framework Keychain operations.
- Writable UI/templates/state live in `~/Library/Application Support/CRATOR`; logs and Matplotlib cache live in their normal Library locations.
- Access export uses bundled Java/Jackcess with atomic replacement.
- Known `.DS_Store`, AppleDouble, and `__MACOSX` metadata are ignored narrowly.
- Bundle ships a blank Gemini seed; credentials resolve from environment and
  then the login Keychain. macOS never falls back to the Windows root/package
  JSON configuration.
- Ordinary OMR keeps the selected safe worker count. Diagnostic display levels
  2–6 use one worker because macOS OpenCV windows are not thread-safe.

The September 2026 portability merge makes shared root source the basis for both
builds. Its owner-accepted local Apple-silicon functional gate is recorded in
[[macos/Mac_Progress|Mac Progress]] and that queue was reset. The October 2026
generic platform (shared code) adds new parity work, pending in [[mac_updates]]
(CHG-20261003-01…08, CHG-20261004-01/02): bundle dependencies and models,
`freeze_support` in every frozen path that spawns processes (runner pool,
offline reader pool, agent grading process), process-group stops, user data
locations, the new UI build with the Guide, and Mac keyboard behaviour (Cmd as
Ctrl, Option as Alt, Fn+F1). See [[Knowledge/CRATOR/01_Current/Platform Parity Matrix|Platform Parity Matrix]].
Public distribution is still gated by a
valid live Gemini success test, Developer-ID signing/notarization and signed-app
replacement persistence, a newer-version assisted update, and same-source
Windows packaging validation.
