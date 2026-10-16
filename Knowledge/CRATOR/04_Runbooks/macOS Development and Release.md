---
type: runbook
status: current
platforms: [macos]
last_verified: 2026-10-16
tags: [crator, runbook/macos]
---

# macOS development and release

The Mac app (**OMR CRATOR**, 2.0.0 and later) is built, tested and signed on an Apple-silicon Mac from
the same source as Windows. Why it is built this way: [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]].
The exact commands are canonical in `macos/PACKAGING.md`; what every file in `macos/` is: `macos/README.md`;
the evidence of the current build: [[macos/Mac_Progress|Mac Progress]]. A Windows machine can prepare shared
source but cannot certify anything about the Mac app.

## Every time shared code changed on Windows

1. Sync the checkout (GitHub), read [[mac_updates]] and `macos/PARITY.md`; anything marked as affecting Mac
   files is applied inside `macos/`.
2. `macos/release/make_build_env.sh` only if a `requirements*.txt` changed (pins equal the Windows release;
   OpenCV comes from `build_opencv.sh`, [[Knowledge/CRATOR/05_Decisions/ADR-033 - OpenCV Without FFmpeg on macOS|ADR-033]]).
3. `macos/run_tests.sh`: shared + Mac suites, never touching the real Keychain, Finder, folder chooser or browser
   (plain `pytest` on a Mac would; see the challenges note).
4. If a Mac build-time correction (`macos/release/mac_text_patches.json`) no longer fits, the build stops and
   names it: the shared source changed there. Re-check it; delete entries Windows has adopted.

## Build and gate a candidate

1. `macos/release/build.sh --mode test --entitlement paid` (TEST keys, loopback services: **never publish**).
2. `macos/release/gates/test_licence_server.sh start`, then
   `macos/release/gates/run_gates.sh --app "macos/dist/<build>/OMR CRATOR.app" --mode all --owner-scans <folders>`.
   The 14 gates: static, hardening, selftests, startup, licensing, samples, speed, tamper, readonly,
   lifecycle, keychain, updates, launcher, ui. All must pass; stop the licence server afterwards.
3. New or changed runtime packages stop the build at the notices gate: rebuild once with `--refresh-notices`,
   review the licences in `macos/release/legal_third_party` (must allow a closed-source paid app).

## Release

1. `macos/release/build.sh --mode production --entitlement paid --unsigned` (anyone).
2. Optional proof: `python -m macos.release.gates.dry_run_signing <build>/pending-signature.json`.
3. **Owner:** `macos/release/sign_release.sh <build>/pending-signature.json` (key
   `~/Documents/CRATOR-secrets/release-keys/rel-2026a.pem`, passphrase typed only in the Terminal).
4. Upload as `UPLOAD-STEPS.txt` says to the existing `vX.Y.Z` in `SiddiumCore/CRATOR-releases`: the Mac ZIP,
   the stable alias `CRATOR-macOS-arm64.zip`, the `.sha256`, and the re-signed two-platform `release.json`(+`.sig`).
   Only while that release is not immutable; later versions publish both platforms together.
5. Website Mac download: `macos/WEBSITE.md`. Then record evidence in Mac Progress and `macos/CHANGELOG.md`.

## Rules

- Never copy the Windows `gemini_config.json` (or any key) into the Mac app; Mac keys live in the Keychain.
- TEST builds stay in their own `macos/dist/<build>/` folder; only a signed production build becomes
  `macos/dist/OMR CRATOR.app` and the release ZIP names.
- Copy built apps with `ditto` (keeps the extended attributes that hold data-file signatures).
- UI test agents must not press buttons that open native Finder windows or folder choosers on the owner's
  screen; intercept `/api/pick/*`, `/session/*/pick_*`, `/api/runs/open` and the open-in-Finder routes.
- Do not upload, publish or deploy without the owner's instruction.
