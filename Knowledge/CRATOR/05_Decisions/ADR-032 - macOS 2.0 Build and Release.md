---
type: decision
status: accepted
platforms: [macos]
last_verified: 2026-10-16
tags: [crator, decision/adr, macos, release, nuitka, signing]
---

# ADR-032 — macOS 2.0: Nuitka payload, native launcher, owner-signed release

- Status: accepted (owner decisions of 15 October 2026)
- Date: 2026-10-15
- Supersedes: the 1.1.x PyInstaller Mac build (`macos/legacy_pyinstaller/`) for 2.0 and later.
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-026 - Release Build and Tamper Check|ADR-026]] (inventory, encrypted
  models, compiled code) and [[Knowledge/CRATOR/05_Decisions/ADR-007 - Assisted macOS Updates|ADR-007]] (assisted updates).
- Platforms: macOS on Apple silicon; the shared code is unchanged by this decision.

## Context

CRATOR 2.0.0 is sold with paid licences, a free demo and signed updates. The 1.1 Mac app was a PyInstaller
bundle without licensing, readable Python inside, and macOS 26 as minimum. A 2.0 Mac app had to give the
same protection as Windows, keep reading results identical to Windows, ship in the same signed release feed,
and stay maintainable from one folder (`macos/`) copied between the Mac and Windows checkouts.

## Decision

- **Build from the `launch` line** (2.0.0). App name **OMR CRATOR** (`OMR CRATOR.app`, bundle id
  `org.crator.omr`), Apple silicon, minimum **macOS 14.0** (computed from every Mach-O at build time).
- **Nuitka multidist payload** like Windows: `Contents/MacOS/payload/CRATOR` (agent) and `CRATORRunner`
  (runner) from one compilation; wrappers named exactly `CRATOR.py` / `CRATORRunner.py` (dispatch is
  case-sensitive on macOS); `multiprocessing.freeze_support()` first. Everything under `payload/` is in the
  signed inventory; models are AES-GCM encrypted per build.
- **Native Cocoa launcher** (`macos/release/launcher/OMRCrator.m`) as the bundle's main executable, outside
  the inventory because Apple writes the bundle signature into it last. It owns the Dock icon and menu,
  reopens the browser, holds an App Nap exemption, and on Quit sends SIGTERM to the agent (SIGKILL after 20 s).
- **Apple signing inside-out with the hardened runtime always**, ad-hoc for now (`disable-library-validation`
  only in the ad-hoc entitlements); Developer ID + notarization prepared, not run (no Apple account yet).
- **Two-step release, like Windows:** `build.sh --mode production --unsigned` compiles and Apple-signs the
  payload; the owner runs `sign_release.sh` (passphrase via getpass, three tries) which signs the inventory
  and the feed with `rel-2026a`, signs launcher and bundle, ZIPs with `ditto`, re-verifies the extracted copy.
  The Apple identity is fixed at build time; signing refuses a different one.
- **One feed for both platforms:** when Windows already published the version, the published `release.json`
  is kept byte for byte and the `mac-arm64` asset is added (`macos/release/feed.py`), then re-signed.
- **TEST builds never become "latest":** only a signed production build is copied to `macos/dist/` top level.
- **Shared-code corrections the Mac needs** are exact old→new text edits applied to the build's staged copy
  (`macos/release/mac_text_patches.json`), never to the checkout, and reported in `macos/FINDINGS.md` until
  the shared source adopts them (an adopted edit is recognised and skipped).

## Alternatives considered

- *PyInstaller as in 1.1:* rejected; readable bytecode, no parity with the Windows protection.
- *Agent as the main executable:* rejected; the bundle signature would change bytes the inventory lists.
- *Signing on the build Mac with the key in a file or environment:* rejected; the passphrase stays with the
  owner, as on Windows.
- *A separate Mac feed or tag:* rejected; one version, one feed, one licence model.

## Consequences and risks

- First open needs **Open Anyway** until Developer ID + notarization (website and README say so).
- The two-step flow means every production build waits for the owner. A dry run with a throwaway key
  (`macos/release/gates/dry_run_signing.py`) proves the step without the real key.
- Mac-only corrections of shared code must be adopted on Windows, or both apps drift (WINDOWS_HANDOFF.md).

## Invariants

- The Mac app reads sheets exactly like the source code (samples gate: 20 sets, 1,023 sheets identical).
- No `.py`/`.pyc` of CRATOR, no plain model, no Gemini file, no GPL video library, no test package ships.
- Licence key only in the login Keychain (`/usr/bin/security`); nothing is written inside the app.

## Validation

All 14 Mac gates (`macos/release/gates/mac_gates.py`), the full shared + Mac test suite, five UI campaigns
and the owner's 990 sheets: [[macos/Mac_Progress|Mac Progress]]. Procedure: `macos/PACKAGING.md`.

## Related code and notes

`macos/release/build_release_mac.py`, `macos/launcher.py`, `macos/platform.py`, `macos/self_test.py`,
[[Knowledge/CRATOR/04_Runbooks/macOS Development and Release|macOS Development and Release]],
[[Knowledge/CRATOR/05_Decisions/ADR-033 - OpenCV Without FFmpeg on macOS|ADR-033]],
[[Knowledge/CRATOR/06_Challenges/macOS Portability Challenges|macOS Portability Challenges]].
