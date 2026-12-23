---
type: product
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-09
tags: [crator, contract/output]
---

# Output data contract

## Generic runs (every library template)

Defined in [[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014]]:

- Files are named after the output folder: `<folder>.csv`, `<folder>.xlsx`, and
  an optional Access database (Access is off by default): a Jet 4 `<folder>.mdb` (Access 2002-2003) in the
  SilverZone edition since 23 November 2026, `<folder>.accdb` before (the owner's ERP reads `.mdb`; ADR-054's
  addendum of 23 November 2026).
- Columns: `File`, then the template's output columns in template order, then
  `Error`, `Status`, `Review Notes`, `Folder`, `File Path` (`Error` added in the in-house edition, [[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]).
- `Error` is `1` for a sheet with status `error` (unreadable image, markers not found or refused frame, alignment
  unsure) and `0` otherwise; Excel writes it as a number. An Error row leaves every bubble column blank
  (`fields.answer_columns`: every output column that is not a zone's); barcode, ICR and handwriting columns stay.
  A reviewer's verify or edit resolves the error (`Error` 0, answers exported).
- With Second mark **Decide** (the edition's default, [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]], [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]) a single-answer question with several marks exports
  the letters the policy keeps (for example `AB`) and raises no review issue.
- For the built-in Olympiad template the template columns are `F001`–`F050`,
  the barcode columns, then `Parent_Name`, `Mobile_No`, `Email`,
  `Whatsapp_Username` (62 template columns).
- Identifiers remain textual (CSV is UTF-8 with BOM and fully quoted); leading
  zeros and exact values are never coerced away.
- CSV, XLSX and Access represent the same columns, row order and values.
- Each `sheets.jsonl` record has `sha256` (64 lowercase hex, or `""` if unreadable): identifies the scanned image's content; used by demo seals. Export columns stay the same.
- Row order follows the input order even when the run is parallel; nested
  input paths are kept (`Folder`, `File Path`).
- `Status` is `ok`, `review` or `error`; `Review Notes` explains every issue and
  every reviewer edit. In the in-house edition an alignment-unsure sheet (`frame_check`) is `error`; its read answers
  stay in the run record for the reviewer.
- `frame_check` has a second meaning since [[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]:
  the sheet is printed on another form than the template. `Review Notes` says which of the two it is.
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

## Reader totals (enforced builds only)

Handwriting rows may add `reading: {offline: N, ai: N}`: only the number of
boxes attempted by each reader, including failed reads. A completed extraction
writes `reading-counts.json` next to `handwriting.jsonl`, containing those two
numeric totals for fresh attempts in that operation (cached rows are excluded).
For a combined run this is in the handwriting stage; for a post-run read it is
in `.crator`. The agent consumes this tiny result rather than inspecting values,
paths or error messages for statistics. The runner has no telemetry recorder.

An explicitly chosen AI unsure pass may add integer `boxesRead` to its local
`ai-unsure` result, counting attempted handwriting/boxed-field crops. The agent
counts that result once at job completion. These additions are absent when
licensing is off. They change no CSV/XLSX/Access columns, exported values,
evaluation output, demo digest or signed receipt.

## Demo batches (enforced builds only)

Paid and development exports keep their existing formats. Only demo runs add the
following identities and receipts:

- `.crator/run.json.demo`: `{ "runId": "<UUID4>", "ticketId": "<server id>", "granted": N }`.
  A combined bubbles/handwriting batch shares these identities and one reservation.
- `.crator/ticket.json`: the original signed ticket envelope (`payload`, `sig`, `kid`).
- `.crator/seal.json`: the signed confirmation envelope, binding this PC, run, ticket,
  actual `used` and `digest`. The digest is SHA-256 over sorted numeric `i` records, each
  UTF-8 `f"{i}:{sha256}\n"`; empty hashes are permitted and an empty batch hashes empty bytes.
  Changes to reviewed values never change this digest.
- `.crator/seal.pending.json`: an optional local pending note. The durable retry request is
  in the licence manager's `state.json.pendingSeals`; it is removed after confirmation.
  Results summary reports `sealPending` for demo runs. Results and review remain available;
  Evaluate waits for confirmation. Existing evaluation results remain viewable.
- `.crator/seal.failed.json`: `{ "runId": "<UUID4>", "ticketId": "<server id>", "code": "<refusal>" }`
  after a permanent server refusal, only while that run/ticket is still in the folder.
  The retry is removed; summary reports `sealPending: false` and `sealFailure: <code>`.
  A full licence can evaluate the batch. Demo validation also verifies the saved signed
  ticket against the entire `run.json.demo` block, including the grant.
- A demo journals completed records into `.crator.new/sheets.jsonl`. On failure/Stop the
  finishing agent promotes that partial demo record so it can be sealed accurately, keeping
  the previous record in `.crator.prev`. It trims an interrupted final JSONL line. Existing
  exported files remain intact. This is the deliberate demo exception to success-only staging.
- Handwriting re-reads use no scans. Only recorded images are eligible; a changed image is
  skipped with `imageChanged: true` and a review issue, without changing the sealed hash.
- Protected snapshots use `template.locked`; their content is decrypted only in memory.

Demo checked sheets and both evaluation PDFs show `CRATOR DEMO`. Every XLSX sheet has a
`CRATOR demo` page header/footer and document comments `Made with the CRATOR demo`.
Cell values and columns are unchanged. CSV, Access, crops, designer/print PDFs and JPG
compression are unchanged. Paid/development outputs have no added marks or properties.

## Legacy runner (`templates/main`)

- 65 ordered columns; `F001`–`F050` answers; final four `Parent_Name`,
  `Mobile_No`, `Email`, `Whatsapp_Username`; `Template Used` is `Main` for both
  baseline sheets.

Windows creates Access output through its current Access/ACE path. macOS uses Java/Jackcess and verifies the resulting database. Platform implementation may differ; this contract may not.

Regression baseline: [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].
