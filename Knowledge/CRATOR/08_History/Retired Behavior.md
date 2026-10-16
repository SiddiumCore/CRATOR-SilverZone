---
type: history
status: retired
platforms: [shared]
last_verified: 2026-10-16
tags: [crator, history/retired]
---

# Retired behavior

- Visible Junior/Senior program selection and automatic template UI switching.
- Reliance on a “Default template” result for the current physical sheets.
- Requiring `setLayout` to make normal sheets process.
- Running Gemini inline so OMR waits for network responses.
- Showing unselected JPG/OMR cards and output actions.
- Editing Gemini keys in the Windows UI.
- Tkinter folder dialogs.
- Eager Matplotlib import/font-cache creation during ordinary startup.
- Blindly copying generated hashed UI assets instead of rebuilding from source.
- Treating Windows updater logic as portable to a signed macOS app bundle.
- The PyInstaller Mac build of 1.1.x (`CRATOR.app`, macOS 26+, Python inside): replaced in 2.0 by the Nuitka
  build ([[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032]]); its files are kept in
  `macos/legacy_pyinstaller/` for reference only.
- Separate project folders per branch (`OMR` for master, `OMR_launch`, `OMR_site` as git worktrees) and copying
  folders between computers: since 16 October 2026 one folder (`OMR_launch`) synced through GitHub, with
  branches instead of new folders.

Compatibility code may exist for an upstream caller, but it must not silently restore retired product behavior.

