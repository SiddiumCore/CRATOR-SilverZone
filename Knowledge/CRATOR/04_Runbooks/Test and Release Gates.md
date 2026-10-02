---
type: runbook
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, runbook/testing]
---

# Test and release gates

## Source gate

- Run focused tests for every touched subsystem, including failure/cancellation paths.
- Compile/import shared modules and load `templates/main/template.json`.
- Validate lazy Matplotlib: ordinary OMR imports do not load `matplotlib.pyplot`; level-6 diagnostics retain the expected figure size.
- Validate platform guards: Windows reports Windows capabilities and rejects the Mac-only template-folder route; Mac-specific imports do not break Windows.
- If UI changed, run the TypeScript/Vite production build and prove `web/dist` and `docs` are synchronized.
- Never change current behavior merely to satisfy obsolete JR/SR or upstream snapshot fixtures.

## Current regression behaviors

- Two baseline sheets resolve to `Main`, retain deterministic order, populate 50 answers, and produce 65 columns.
- One- and multi-worker OMR values match.
- OMR-only, standalone contact, combined processing, partial Gemini failure, checkpoint resume, stop/cancellation, and finalizer paths behave as documented.
- Finder metadata is ignored narrowly; real hidden content is retained.
- JPG and Access outputs use atomic publication/replacement.
- Duplicate runs are rejected before output preparation.
- Updater is blocked during work and handles success/failure/rollback states.
- With logs collapsed, no log-tail/stream request or per-line UI state churn
  occurs and all progress cards still update. Opening/refreshing logs returns at
  most 20 labeled recent lines during and after terminal states; errors remain
  visible while collapsed and backend files remain intact.

## Packaged gate

Test the actual final archive in a new disposable location. Verify identity/version, UI/assets, package layout, config policy without exposing secrets, APIs, worker launch, representative real processing, output schema, shutdown, and release of port `5757`.

Actual-Mac verification is mandatory before reporting the merged Mac source as
locally verified. A public Mac release additionally requires a valid live
Gemini success check, stable Developer-ID signing/notarization/stapling, a
clean-Mac install/manual replacement test that proves Keychain persistence, and
a true newer-version assisted-update cycle. A dual-platform release also needs
the Windows package rebuilt and validated from the identical source and version.
See [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].
