---
type: reference
status: current
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, reference/glossary]
---

# Glossary

- **Agent** — local FastAPI service bound to loopback port `5757`.
- **CRATORRunner** — Windows worker executable for processing jobs.
- **Main** — the single current production OMR template.
- **Marker alignment** — geometric sheet normalization using the printed corner markers.
- **Thin-stroke fallback** — bounded detection for light/two-stroke marks inside the currently evaluated bubble center.
- **Combined mode** — OMR and Gemini run independently, followed by result finalization/merge.
- **Standalone contact mode** — Gemini contact extraction against existing sheets/results with checkpoint resume.
- **Managed path** — updater-owned application content replaced as one versioned set.
- **Seeded path** — included in a fresh package but preserved during updates, such as the Windows Gemini config.
- **Application Support** — writable Mac state under `~/Library/Application Support/CRATOR`.
- **Keychain** — macOS credential store used for the Gemini key.
- **ACE** — Windows Access Database Engine used for `.accdb` creation.
- **Jackcess** — Java library used by the Mac Access exporter.
- **Pages UI** — GitHub Pages copy of the production React build in `docs/`.
- **Parity queue** — [[mac_updates]], listing shared/Windows changes still requiring Mac replication or verification.
- **Actual-Mac verification** — tests performed on macOS hardware; it cannot be claimed from a Windows-only run.

