---
type: status
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-26
tags: [crator, status/parity]
---

# Platform parity matrix

Version **2.1.0** (Windows and Mac published 26 October 2026). "Mac verified" means exercised on the built Mac app
(OMR CRATOR, Apple silicon, TEST build of the release source) by its gates, the shared test suite, the UI campaigns
of 15 October 2026 or the 2.1.0 checks of 25 and 26 October 2026; evidence in [[macos/Mac_Progress|Mac Progress]]
and `macos/PARITY.md`. It does not imply Developer-ID signing, notarization or a
clean-Mac installation.

| Feature | Windows | macOS | Mac status / evidence |
| --- | --- | --- | --- |
| Packaging | Nuitka payload, native launcher, Inno Setup installer | Nuitka payload (`CRATOR`, `CRATORRunner`) + native Cocoa launcher in `OMR CRATOR.app`, ZIP | [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]; static gate |
| Minimum OS | Windows 10 64-bit | macOS 14 Sonoma, Apple silicon | computed from every Mach-O at build time |
| Local UI/API | `127.0.0.1:5757` | Same; the launcher starts the agent, Dock click reopens the browser | startup gate, campaigns A–E |
| Sheet reading, workers | Process × thread runner | Same code, compiled; spawn pools; up to the Mac's own maximum of workers (9 threads on the M1 Pro, F36, 2.1.0) | samples gate: identical to source on 1,023 sheets; speed gate ≥ source; 2.1.0 with P1: +96% to +135% sheets/min on long batches, 300-sheet benchmark -0.96% |
| Licence, demo, offline file | Licence server, signed leases | Same; Mac `os_info` corrected (FINDINGS F15); disk part from the Data volume since 2.1.0 (F2), a 2.0.0 state opens once and is re-signed | licensing gate, campaign D; 2.0.0 to 2.1.0 upgrade on the same data (26 October 2026) |
| Licence key storage | DPAPI-protected `state.json` | Login Keychain `CRATOR/Licence` via `/usr/bin/security -i` (since 2.1.0 the key is never on a command line, F3) | keychain gate (real Keychain, cleaned up) |
| AI key | `gemini_config.json` / environment / Credential Manager | Environment, then Keychain `CRATOR/GeminiAPIKey`; never a JSON file | shared tests, Mac self-test; **real Gemini key not yet tried** |
| Tamper check | Signed inventory, read-only on change | Same over the whole payload; a stray `.dylib` or `.so` counts as a change since 2.1.0 (F6) | tamper gate, read-only disk image gate |
| Access export | ACE | Bundled Java 17 + Jackcess | licensing gate (`.accdb`), Mac self-test round trip |
| Templates library, Drawer, Designer, Print | Shared | Same; user templates in `~/Library/Application Support/CRATOR/UserData` | campaign B (print → scan → read back exact) |
| Evaluate, reports, checked sheets | Shared | Same | campaign C (all results recomputed independently) |
| Results review | Shared | Same | campaign A (29 runs reconciled) |
| Tools (JPG, file names) | Shared | Same; Finder metadata files ignored | campaign D |
| Guide, keyboard | Ctrl, Alt, F1 | Cmd = Ctrl, Option = Alt, F1/Fn+F1 | campaigns A–D |
| Stop / Quit | Worker tree ends | SIGTERM from the launcher ends every runner process | lifecycle gate (5 processes gone in 0.22 s) |
| Background speed | Windows throttling handled | App Nap exemption in the launcher | launcher gate (4,041 sheets/min in background) |
| Updates | Automatic staged replacement; frozen launcher, pinned by hash ([[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]) | Assisted: verified ZIP into Downloads, user replaces the whole app, so no launcher pin, version folders or update lock | updates gate (signed TEST feed) |
| Release feed | `release.json` (`win-x64`) | Same feed, `mac-arm64` added, Windows entry kept byte for byte | signing dry run |
| Code signing | Authenticode (when available) | Ad-hoc + hardened runtime; injection refused; **not notarized: "Open Anyway" once** | hardening gate |
| Folder chooser, Open in Finder | PowerShell dialog, `os.startfile` | `osascript` chooser, `open` | **not yet checked by hand** (tests must not open them) |
| macOS folder-access prompts | none | Downloads/Documents/Desktop ask once | **not yet checked by hand** |
| UI corrections F18 to F22 | adopted in the shared source 16 October 2026 (`9aeda0a`, UI build `ff3fbb8`); shipped in Windows 2.1.0 | applied in the Mac build | ui gate (WebKit + Chromium) |

Related: [[Knowledge/CRATOR/03_Architecture/Platform Integration|Platform Integration]],
[[Knowledge/CRATOR/03_Architecture/Updater Architecture|Updater Architecture]],
[[Knowledge/CRATOR/04_Runbooks/macOS Development and Release|macOS Development and Release]] and [[mac_updates]].
