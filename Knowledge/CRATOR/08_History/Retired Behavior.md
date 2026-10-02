---
type: history
status: retired
platforms: [shared]
last_verified: 2026-09-17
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

Compatibility code may exist for an upstream caller, but it must not silently restore retired product behavior.

