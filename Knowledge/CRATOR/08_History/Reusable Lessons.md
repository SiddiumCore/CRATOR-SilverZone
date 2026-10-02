---
type: pattern
status: current
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, pattern/reusable]
---

# Reusable lessons

- Separate browser UX from a loopback native agent when a local desktop workflow needs folders, multiprocessing, and native dependencies.
- Define behavioral contracts separately from platform adapters; CSV/Access parity does not require identical native libraries.
- Keep network and CPU pipelines in separate processes with independent progress and one explicit finalizer.
- Treat partial external-service failure as row-level data status, not total-job failure.
- Make output publication atomic and cancellation-aware.
- Treat credentials as platform/user state, never updater-managed application code.
- A self-updater needs an exact managed set, immutable versioned release, staged helper, exact-version health check, and whole-set rollback.
- A Windows directory updater is not a macOS bundle updater; respect signing, notarization, symlinks, and permissions.
- Stable asset names simplify latest-download links; immutable tags preserve trust.
- Test the archive you will publish, not only source or loose build output.
- Keep current handoff, durable knowledge, parity queue, and history as distinct documents.
- Cleanup is a validated release operation, not an aesthetic deletion pass.

