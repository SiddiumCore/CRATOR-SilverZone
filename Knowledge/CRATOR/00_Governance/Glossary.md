---
type: reference
status: current
platforms: [shared]
last_verified: 2026-10-23
tags: [crator, reference/glossary]
---

# Glossary

- **Agent** — local FastAPI service bound to loopback port `5757`.
- **CRATORRunner** — Windows worker executable for processing jobs.
- **Main**: the 1.x single production OMR template. Superseded by
  [[Knowledge/CRATOR/05_Decisions/ADR-011 - Generic Template Model and Library|ADR-011]]: it lives on as the
  built-in template `olympiad-50` (`templates/library/olympiad-50`), and any sheet can now be a template.
- **Owner's batches (EBSR, EBJR, RBSR)**: names of the owner's real scanned Olympiad-style batches, for example
  EBSR002 (1,289 sheets), EBSR125 (447), RBSR018 (543), EBJR002 (403). Real student data: read-only under
  `C:\Users\Siddh\Downloads\Test\`, never in the repository; record counts and speeds only. What the letters stand for
  is not recorded ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]).
- **Marker alignment** — geometric sheet normalization using the printed corner markers.
- **Thin-stroke fallback** — bounded detection for light/two-stroke marks inside the currently evaluated bubble center.
- **Combined mode** — OMR and Gemini run independently, followed by result finalization/merge.
- **Standalone contact mode** — Gemini contact extraction against existing sheets/results with checkpoint resume.
- **Managed path** — updater-owned application content replaced as one versioned set.
- **Seeded path**: included in a fresh package but preserved during updates. In 1.x this was the Windows Gemini
  config; since 2.0 no package carries a Gemini key (ADR-026): an installed copy copies an older installed copy's
  `%APPDATA%\CRATOR\settings\gemini_config.json` once, else creates it blank.
- **Application Support** — writable Mac state under `~/Library/Application Support/CRATOR`.
- **Keychain**: macOS credential store used for the Gemini key and, since 2.0, the licence key (`CRATOR/Licence`).
- **ACE** — Windows Access Database Engine used for the Access file's creation (`.accdb`; in the SilverZone edition a
  Jet 4 `.mdb` since 23 November 2026).
- **Jackcess** — Java library used by the Mac Access exporter.
- **Pages UI** — GitHub Pages copy of the production React build in `docs/`.
- **Parity queue** — [[mac_updates]], listing shared/Windows changes still requiring Mac replication or verification.
- **Actual-Mac verification** — tests performed on macOS hardware; it cannot be claimed from a Windows-only run.

