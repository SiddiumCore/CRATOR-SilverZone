---
type: product
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-04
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
- Each `sheets.jsonl` record has `sha256` (64 lowercase hex, or `""` if unreadable): identifies the scanned image's content; used by demo seals. Export columns stay the same.
- Row order follows the input order even when the run is parallel; nested
  input paths are kept (`Folder`, `File Path`).
- `Status` is `ok`, `review` or `error`; `Review Notes` explains every issue and
  every reviewer edit.
- With handwriting reading off, handwriting columns are blank. A per-sheet
  Gemini or offline-reader failure leaves that sheet's handwriting cells blank
  and listed for review; final outputs are still produced.
- A handwriting reading that is stopped (or crashes) keeps the rows it already
  read: during processing `handwriting.keep_partial_results` writes them into
  the run record (values show in Results at once); after the run, **Stop
  reading** keeps the attempts in `.crator/handwriting.checkpoint.jsonl` and
  **Continue reading handwriting** adds them without reading those sheets again.
  A stopped or failed **Read handwriting again…** puts the previous checkpoint
  and `handwriting.jsonl` back unchanged; when it finishes, a sheet whose new
  reading failed keeps its earlier values (`handwriting.keep_earlier_values`).
  A finished post-run reading rebuilds every result file the batch already has
  (CSV, XLSX and Access).
- **Export selected** (Results bulk action) writes only a CSV and an XLSX of the
  selected sheets, in run order, into the results folder as
  `<folder> - <n> selected - YYYY-MM-DD HH.MM.SS.csv/.xlsx` (` (2)`, ` (3)` … if
  that name exists; `export.selected_stem`); the XLSX Run info sheet records the
  selection and time. The full result files are not touched.
- Evaluation adds separate files (`<folder>_Results.xlsx`, optional
  `<folder>_Results.csv`, `<folder>_Analysis.pdf`, optional
  `<folder>_Student_Reports.pdf`) and never rewrites the run outputs. They go to
  the results folder or to a chosen output folder (absolute path, created when
  its parent exists, never inside a `.crator` folder;
  `scoring.pipeline.resolve_files_dir`); the grading record
  (`evaluation.json`, `evaluation_result.json`, `evaluation_summary.json` with
  the chosen folder) always stays in the run's `.crator`.
- Every grading file is written as `<name>.tmp-<pid>` and moved into place when
  complete; a stopped grading process has its temporary files deleted
  (`scoring.pipeline.remove_temp_files`).
- Downloads whose names may hold any script (answer-key template, designer
  preview PDF) send an ASCII `filename` plus the real name as RFC 6266
  `filename*=UTF-8''…`.
- Cancellation, a failed re-run or a failed Access replacement never corrupts
  the previous valid outputs or run record (`.crator` is staged and swapped in
  only on success).

## Legacy runner (`templates/main`)

- 65 ordered columns; `F001`–`F050` answers; final four `Parent_Name`,
  `Mobile_No`, `Email`, `Whatsapp_Username`; `Template Used` is `Main` for both
  baseline sheets.

Windows creates Access output through its current Access/ACE path. macOS uses Java/Jackcess and verifies the resulting database. Platform implementation may differ; this contract may not.

Regression baseline: [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].
