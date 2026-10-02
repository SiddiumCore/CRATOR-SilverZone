# CRATOR macOS parity queue

Status: **No pending macOS parity items**

This file records shared or Windows-side changes that still need replication
and verification on a real Apple-silicon Mac. The owner accepted the 17
September 2026 implementation, and the actual-Mac `v1.1.2` build and final gate
passed on 17 September 2026. Its durable evidence is recorded in
`macos/Mac_Progress.md`, `Current_Progress.md`, and the CRATOR knowledge vault.

The subsequent Windows review changed only the Windows PowerShell cleanup and
documentation: cleanup now protects `macos/dist`, `.app` bundles, runtimes, and
dependency trees while removing transferred `__MACOSX`/Finder debris. No Mac
runtime parity work is required for that Windows-only safeguard.

Never copy the Windows root `gemini_config.json` into a Mac bundle. The Mac seed
must remain exactly `{"gemini_api_key": ""}`, and credentials must use
environment variables or the macOS login Keychain.

For each future shared change, add an item below and retain it until the owner
accepts the corresponding actual-Mac verification.

## Empty item template

```markdown
## CHG-YYYYMMDD-01 — Short title

- Status: Pending Mac replication
- Windows/shared change:
- Behavioral contract:
- Why it changed:
- Shared files changed:
- Windows-only files changed:
- Mac files likely affected:
- Exact symbols/logic to merge:
- Platform guards required:
- UI/docs/release impact:
- Mac commands and tests:
- Expected results:
- Risks and rollback:
- Completion evidence:
```
