# OMR CRATOR for macOS: changelog

Newest first. App versions follow the shared `agent/version.py`; tooling changes are listed with
the release they first shipped in.

## 2.1.0 for macOS (published 26 October 2026)

The Mac build of CRATOR 2.1.0, published in the same release as Windows 2.1.0 (build
`2.1.0-541c77c-20261025T211119Z`; evidence in `Mac_Progress.md`, item by item in `PARITY.md`).

**For users**
- Faster reading: each batch tries its own marker size first. On an M1 Pro: 1,200 olympiad sheets 4,148 → 8,126
  sheets per minute, the owner's batches +117% and +135%; every sheet reads as before.
- A solidly filled one- or two-bubble question that read blank is now read from the bubble's centre and flagged
  for checking (F23); a sheet lined up by wrong corner marks is refused, or flagged "Alignment unsure" (F24).
- Every worker is used when the worker count does not divide evenly (9 workers really run 9; F36).
- The fixes of the 24–25 October inspection and F25–F35 (Results, Evaluate, Templates, Print, Guide), and Tab
  that never stops inside a dialog.
- The owner's new app icon in the Dock, Finder and Launchpad.
- Licence: the Mac is recognised by its Data volume, which macOS updates do not change, so an update no longer
  makes CRATOR ask for the Terms again (F2; a 2.0.0 licence state carries over once); the licence key never appears
  on a command line while it is stored (F3).

**Protection**
- The tamper check also reports an added `.so` or `.dylib` library (F6).

**Under the hood**
- The Keychain stand-in of the tests reads `security -i` from standard input; the Mac test guard no longer skips
  shared tests itself (they carry their own Mac skips).
- Gates: they wait until the licence is read after start-up; the launcher gate keeps its Keychain stand-in outside
  `~/Documents` (an app opened from the Dock that reads files there makes macOS ask the user for permission).

## 2.0.0 for macOS (published 16 October 2026, Mac files replaced 17 October 2026)

- 17 October: the Mac files of v2.0.0 were replaced, before the website linked them, by a build with the shared Tab
  fix: in the first-run dialog Tab stopped at the E-mail field (a regression of the Mac F20 correction). The Mac
  build now uses the shared source without corrections (Windows adopted all 22).

The first Mac build of CRATOR 2.0 (the version sold on the website), named **OMR CRATOR**.

**For users**
- The CRATOR 2.0 product on a Mac: licences and the free demo, Templates (drawer, designer,
  printing), Evaluate with reports and checked sheets, offline handwriting and boxed-character
  reading, Results review, Tools, the in-app Guide, signed assisted updates.
- New app name and icon in the Dock: **OMR CRATOR**. Clicking the Dock icon reopens the browser
  window; ⌘Q / Dock / logout quit cleanly (running batches stop, no stray processes).
- Runs on **macOS 14 Sonoma or newer** (the 1.1 Mac app needed macOS 26).
- Works behind school firewalls that inspect HTTPS: the app trusts the certificates macOS trusts.
- Access (.accdb) export works without Microsoft Access (bundled Java + Jackcess).
- Corrections found by the Mac UI test campaigns (also reported for Windows in `FINDINGS.md`):
  the collapsed sidebar's Expand button works wherever you click it and its icons are named for
  VoiceOver; in Safari, Tab stays inside dialogs and the screenshot viewer; the AI key panel explains
  when an environment variable supplies the key; Evaluate no longer writes the Excel workbook when
  "Excel results" is unticked.

**Protection (same level as Windows 2.0)**
- CRATOR's code is compiled to machine code (Nuitka), not shipped as Python.
- Signed tamper check of every payload file; AI models encrypted per build.
- Hardened runtime on every executable: code injection at launch (`DYLD_INSERT_LIBRARIES`) is refused.

**Under the hood**
- New release build (`macos/release/`): Nuitka payload + native launcher, owner signing step,
  merged two-platform release feed, notices gate, Apple signing inside-out, `ditto` ZIPs verified
  after extraction.
- OpenCV built without the GPL FFmpeg of the PyPI macOS wheel (pixel-identical results).
- Pinned build and test environments matching the Windows release versions.
- Release gates for the Mac (`macos/release/gates/`), a local TEST licence server, isolated test
  instances, Keychain-safe test runner; the `ui` gate checks the UI corrections in WebKit and Chromium.
- Owner signing: `sign_release.sh <pending> [key] [--notarize]`; signing keeps the Apple identity
  chosen at build time; `gates/dry_run_signing.py` proves the whole signing step with a throwaway key.
- The PyInstaller build of 1.1.x is retired (`macos/legacy_pyinstaller/`).

## 1.1.2 for macOS (17 September 2026)

The last PyInstaller build (`CRATOR.app`, macOS 26+, ad-hoc signed). See `legacy_pyinstaller/` and the
history in the root `Full_History_progress_Do_Not_delete.md`.
