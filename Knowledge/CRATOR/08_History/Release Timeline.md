---
type: history
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, history/releases]
---

# Release timeline

- **Pre-2026 consolidation:** browser/local-agent architecture, threaded OMR, barcode safety, and legacy multi-template work evolved.
- **June–July 2026:** product consolidated to one visible `Main` template; template preview/editor, JPG, matching, contact extraction, and workflow UI stabilized.
- **July–August 2026:** OMR/Gemini process isolation, CPU budgeting, standalone contacts, partial-failure merge, updater security/rollback, updater progress, and safe build cleanup completed.
- **v1.1.1 Windows:** updater-progress release package and focused packaged OMR smoke documented in [[Current_Progress]].
- **v1.1.1 Mac port:** Apple Silicon app, same-executable workers, Keychain, Jackcess, writable resources, and extensive Mac validation documented in [[macos/Mac_Progress|Mac Progress]].
- **17 September 2026 source integration and local Mac gate:** shared Mac portability changes and lazy Matplotlib were merged into canonical shared source; direct dual download buttons, stable `CRATOR-macOS-arm64.zip`, and assisted verified Mac updates were defined. The Apple-silicon functional gate passed 131 focused tests plus packaged OMR/Access, lifecycle, Keychain, templates, JPG, metadata, lazy diagnostics, browser, and bundle checks. The same-version ad-hoc candidate was not uploaded or published. At that gate, live Gemini success, Developer-ID signing/notarization and Keychain replacement persistence, a newer-version assisted-update cycle, and same-source Windows validation were recorded as unresolved; later entries state what was subsequently accepted or completed.
- **17 September 2026 v1.1.2 authorization:** the owner accepted the shared Mac
  implementation and authorized the next coordinated release. `APP_VERSION`
  advanced to `1.1.2`.
- **v1.1.2 Windows candidate:** safe cleanup, 68 focused current-product tests
  with one expected Windows symlink skip, compilation/template loading, both
  PyInstaller executables, packaged agent/UI/updater/config startup, controlled
  shutdown, and two-sheet CSV/Access OMR smoke passed. `CRATOR.zip` is
  212,365,195 bytes with SHA-256
  `78C0204969EBD21B4389819B10E0A39FB93AE125EF49906D1234FD831F68D739`.
- **v1.1.2 Mac candidate:** 131 tests with one deliberate deselection and one
  warning, compilation/dependency checks, bundle verification, packaged OMR,
  Access, JPG, credential, lazy-Matplotlib, and UI-parity gates passed. The two
  Mac ZIP names are byte-identical at 153,249,402 bytes with SHA-256
  `F886AEDDCF845A5D4D1E121A6BB9233B98EFA41969FADEA7976FCC4F5CE9E8DE`.
  The app is arm64-only for macOS 26.0+, ad-hoc signed, rejected by Gatekeeper,
  and not notarized/stapled. Both platform candidates are ready; public
  dual-platform publication remains pending.

Exact old logs and artifacts remain in [[Full_History_progress_Do_Not_delete]]. Add future release records using [[Knowledge/CRATOR/99_Templates/Release Record Template|Release Record Template]].
