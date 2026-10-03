---
type: product
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-03
tags: [crator, contract/output]
---

# Output data contract

## Generic runs (every library template)

Defined in [[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014]]:

- Files are named after the output folder: `<folder>.csv`, `<folder>.xlsx`, and
  an optional `<folder>.accdb` (Access is off by default).
- Columns: `File`, then the template's output columns in template order, then
  `Status`, `Review Notes`, `Folder`, `File Path`.
- For the built-in Silverzone template the template columns are `F001`–`F050`,
  the barcode columns, then `Parent_Name`, `Mobile_No`, `Email`,
  `Whatsapp_Username` (62 template columns).
- Identifiers remain textual (CSV is UTF-8 with BOM and fully quoted); leading
  zeros and exact values are never coerced away.
- CSV, XLSX and Access represent the same columns, row order and values.
- Row order follows the input order even when the run is parallel; nested
  input paths are kept (`Folder`, `File Path`).
- `Status` is `ok`, `review` or `error`; `Review Notes` explains every issue and
  every reviewer edit.
- With handwriting reading off, handwriting columns are blank. A per-sheet
  Gemini or offline-reader failure leaves that sheet's handwriting cells blank
  and listed for review; final outputs are still produced.
- Evaluation adds separate files (results workbook with designated columns and
  ranks, CSV, PDF analysis) and never rewrites the run outputs.
- Cancellation, a failed re-run or a failed Access replacement never corrupts
  the previous valid outputs or run record (`.crator` is staged and swapped in
  only on success).

## Legacy runner (`templates/main`)

- 65 ordered columns; `F001`–`F050` answers; final four `Parent_Name`,
  `Mobile_No`, `Email`, `Whatsapp_Username`; `Template Used` is `Main` for both
  baseline sheets.

Windows creates Access output through its current Access/ACE path. macOS uses Java/Jackcess and verifies the resulting database. Platform implementation may differ; this contract may not.

Regression baseline: [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].
