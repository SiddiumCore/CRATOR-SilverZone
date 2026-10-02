---
type: product
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, contract/output]
---

# Output data contract

- Production output contains 65 ordered columns for the current template.
- `F001` through `F050` hold OMR answers.
- The final four fields, in order, are `Parent_Name`, `Mobile_No`, `Email`, and `Whatsapp_Username`.
- Identifiers remain textual in CSV and Access; leading zeros and exact values must not be coerced away.
- CSV and Access represent the same schema, row ordering, paths, and values.
- `Template Used` is `Main` for both current baseline sheets.
- Input row order is deterministic even when OMR runs concurrently.
- Input paths are retained correctly, including nested paths.
- With Gemini disabled, all four contact fields are blank.
- With per-sheet Gemini failure, successful contacts are retained and failed/skipped contacts are blank; final outputs are still produced.
- Cancellation or failed Access replacement must not corrupt an existing valid database.

Windows creates Access output through its current Access/ACE path. macOS uses Java/Jackcess and verifies the resulting database. Platform implementation may differ; this contract may not.

Regression baseline: [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].

