---
type: status
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-23
tags: [crator, status/parity]
---

# Platform parity matrix

Version **2.0.0**. "Mac verified" means exercised on the built Mac app (OMR CRATOR, Apple silicon, TEST
build of the release source) by its gates, the shared test suite, or the UI campaigns of 15 October 2026;
evidence in [[macos/Mac_Progress|Mac Progress]]. It does not imply Developer-ID signing, notarization or a
clean-Mac installation.

| Feature | Windows | macOS | Mac status / evidence |
| --- | --- | --- | --- |
| Packaging | Nuitka payload, native launcher, Inno Setup installer | Nuitka payload (`CRATOR`, `CRATORRunner`) + native Cocoa launcher in `OMR CRATOR.app`, ZIP | [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]; static gate |
| Minimum OS | Windows 10 64-bit | macOS 14 Sonoma, Apple silicon | computed from every Mach-O at build time |
| Local UI/API | `127.0.0.1:5757` | Same; the launcher starts the agent, Dock click reopens the browser | startup gate, campaigns A–E |
| Sheet reading, workers | Process × thread runner | Same code, compiled; spawn pools | samples gate: identical to source on 1,023 sheets; speed gate ≥ source |
| Licence, demo, offline file | Licence server, signed leases | Same; Mac `os_info` corrected (FINDINGS F15) | licensing gate, campaign D |
| Licence key storage | Windows Credential Manager | Login Keychain `CRATOR/Licence` via `/usr/bin/security` | keychain gate (real Keychain, cleaned up) |
| AI key | `gemini_config.json` / environment / Credential Manager | Environment, then Keychain `CRATOR/GeminiAPIKey`; never a JSON file | shared tests, Mac self-test; **real Gemini key not yet tried** |
| Tamper check | Signed inventory, read-only on change | Same over the whole payload | tamper gate, read-only disk image gate |
| Access export | ACE | Bundled Java 17 + Jackcess | licensing gate (`.accdb`), Mac self-test round trip |
| Templates library, Drawer, Designer, Print | Shared | Same; user templates in `~/Library/Application Support/CRATOR/UserData` | campaign B (print → scan → read back exact) |
| Evaluate, reports, checked sheets | Shared | Same | campaign C (all results recomputed independently) |
| Results review | Shared | Same | campaign A (29 runs reconciled) |
| Tools (JPG, file names) | Shared | Same; Finder metadata files ignored | campaign D |
| Guide, keyboard | Ctrl, Alt, F1 | Cmd = Ctrl, Option = Alt, F1/Fn+F1 | campaigns A–D |
| Stop / Quit | Worker tree ends | SIGTERM from the launcher ends every runner process | lifecycle gate (5 processes gone in 0.22 s) |
| Background speed | Windows throttling handled | App Nap exemption in the launcher | launcher gate (4,041 sheets/min in background) |
| Updates | Automatic staged replacement | Assisted: verified ZIP into Downloads, user replaces the app | updates gate (signed TEST feed) |
| Release feed | `release.json` (`win-x64`) | Same feed, `mac-arm64` added, Windows entry kept byte for byte | signing dry run |
| Code signing | Authenticode (when available) | Ad-hoc + hardened runtime; injection refused; **not notarized: "Open Anyway" once** | hardening gate |
| Folder chooser, Open in Finder | PowerShell dialog, `os.startfile` | `osascript` chooser, `open` | **not yet checked by hand** (tests must not open them) |
| macOS folder-access prompts | none | Downloads/Documents/Desktop ask once | **not yet checked by hand** |
| UI corrections F18–F22 | adopted in the shared source 16 October 2026 (`9aeda0a`, UI build `ff3fbb8`); ships in the next Windows release | applied in the Mac build | ui gate (WebKit + Chromium) |

Related: [[Knowledge/CRATOR/03_Architecture/Platform Integration|Platform Integration]],
[[Knowledge/CRATOR/03_Architecture/Updater Architecture|Updater Architecture]],
[[Knowledge/CRATOR/04_Runbooks/macOS Development and Release|macOS Development and Release]] and [[mac_updates]].
