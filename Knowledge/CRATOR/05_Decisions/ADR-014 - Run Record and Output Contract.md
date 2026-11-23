---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, decision/adr, outputs]
---

# ADR-014 — Run record and output contract

- Status: accepted (replaces the fixed Olympiad CSV layout for generic runs)
- Date: 2026-10-03
- Platforms: shared

## Context

Review, edits, re-export, grading and handwriting enrichment all need the
per-sheet results after the run. Re-reading CSV/XLSX would lose issues,
confidence and transforms, and different consumers would disagree.

## Decision

Every generic run writes a **run record** in `<output>/.crator/` and builds all
user files from it. The record is built in `.crator.new` and swapped in only
when the run completes; the previous record is moved to `.crator.prev` (one
level), so a stopped or failed re-run never touches reviewed results.

| File | Writer | Content |
|---|---|---|
| `run.json` | runner | summary: input/output dirs, template id/name, columns, page size, counts, workers, seconds, sheets/min |
| `sheets.jsonl` | runner | one record per sheet: `i, file, rel, path, folder, scan, status, issues[], values{}, raw, stats, zones, light, M (page→scan), size, t` |
| `template/` | runner | snapshot of the compiled template and its assets |
| `handwriting.jsonl` | Gemini/local handwriting worker | values per sheet path (+ uncertain columns, errors) |
| `handwriting.checkpoint.jsonl` | handwriting worker | append-only attempts (last wins); lets a stopped or failed reading resume without re-reading done sheets |
| `handwriting.jsonl.previous`, `handwriting.checkpoint.jsonl.previous` | `POST /api/runs/handwriting` with `again` | the earlier rows and checkpoint, set aside while every sheet is read again; put back on failure or cancel, removed on success |
| `handwriting.log` | post-run handwriting job | worker output (progress is parsed from it) |
| `edits.json` + `audit.jsonl` | review UI | reviewer corrections and verified flags; every change audited |
| `evaluation.json`, `evaluation_result.json`, `evaluation_summary.json` | Evaluate | grading settings, full result, dashboard summary (+ the chosen `outputDir`) |

`src/generic/runstore.load_run` is the only reader: it overlays handwriting,
then edits, flags duplicate identity values batch-wide, and recomputes status
(`ok` / `review` / `error`). Parsed engine + handwriting layers are cached by
file signature, so a 50,000-sheet run reloads in ~0.2 s after the first parse
(~3 s) and an edit saves in ~0.4 s.

**User files** (`src/generic/export.build_outputs`), named after the output
folder (`<folder>.csv`, `<folder>.xlsx`, optional `<folder>.accdb`; SilverZone since 23 November 2026: a Jet 4
`<folder>.mdb` instead, ADR-054's addendum):

- Columns: `File`, then the template's output columns in template order, then
  `Status`, `Review Notes`, `Folder`, `File Path`.
- CSV: UTF-8 with BOM, every field quoted (Excel-safe; leading zeros kept).
- XLSX: colour-coded Results sheet (review/error/edited cells) + Run info sheet.
- Access: optional, default **off** (owner decision); same columns.
- **Selected sheets** (`POST /api/runs/export-selected`, `export.export_selected`):
  a CSV and an XLSX of only the selected sheets, in run order, named
  `<folder> - <n> selected - YYYY-MM-DD HH.MM.SS` (`export.selected_stem`
  appends ` (2)`… instead of overwriting); a failed XLSX removes its CSV. The
  full result files are not touched.

**Several sheets at once** (round 2, `POST /api/runs/sheets/bulk`): verify,
unverify, set a value, revert corrections or undo, for listed sheet numbers or
a server-side filter; one `edits.json` write and one audit line per changed
sheet; the answer carries an undo token (the last 20 are kept in memory).

Issue codes: `multi`, `low_conf`, `incomplete`, `invalid`, `unread`,
`duplicate`, `icr_low`, `blank`, `no_markers`, `unreadable`. The review API's
`issueCounts` count sheets (a sheet with two multiple-mark questions counts
once), matching the filtered lists.

**Handwriting after the run** (`POST /api/runs/handwriting`): the run summary
carries a `handwriting` block (`zones`, `engines`, `read`, `sheets`, `done`,
`failed`, `missing`, `unsaved`, `updated`; `runstore.handwriting_progress`
judges each sheet by its last checkpoint attempt; `unsaved` = read by a pass
that stopped, so not in `handwriting.jsonl` yet), from which Results offers
Read, Continue (n left), Retry (n) or, in a menu, Read again (`again: true`:
both files are set aside as `.previous` and put back on failure or cancel; a
sheet whose new attempt fails keeps its earlier value, reported as `kept`).
`GET /api/runs/handwriting/job` returns the reading still running for a folder
so the screen re-attaches after the user leaves; cancelling it stops the worker
tree. It always uses the run's template snapshot, and afterwards rebuilds every
result file the batch already has (Access included; an Access file that cannot
be replaced comes back as `accessWarning`). A reading stopped during
processing keeps its rows through `handwriting.keep_partial_results`
([[Knowledge/CRATOR/03_Architecture/Gemini Contact Pipeline|Gemini Contact Pipeline]]).

## Consequences and risks

- The Olympiad-specific CSV column names/order of v1.1.x are not produced by
  generic runs; the Olympiad built-in keeps the same field names (F001…,
  barcode and contact columns) so downstream sheets map easily.
- `.crator` must stay next to the outputs for review/grading; deleting it leaves
  plain CSV/XLSX only.

## Invariants

- The input folder is never modified (no marker/config copies).
- Every consumer (review, exports, evaluation) reads through `load_run`.
- Edits never rewrite `sheets.jsonl`.

## Validation

`tests/test_runstore.py`, `tests/test_generic_api.py::test_full_run_review_edit_export`,
`tests/test_rerun_safety.py` (staged record), `tests/test_results_bulk.py`
(bulk actions, undo, one write, export selected), `tests/test_review_extent.py`
(zones outside the frame in review), `tests/test_results_round3.py`
(handwriting block, Retry/Continue/Read again, `.previous` restore, half-written
checkpoint line, rebuilt result files, issue counts), `tests/test_followups_round3.py`
(re-attach and Stop reading, reader tree stopped, kept values, Access warnings),
`tests/test_handwriting_partial.py` (partial results on Stop).

## Related code and notes

`src/generic/runstore.py`, `src/generic/export.py`, `src/generic/assemble.py`,
[[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]].

## Amendment (7 October 2026): straightening kept for later readings

- `M` (the page→scan matrix) is written at full precision, and a new `scan`
  field holds the scan's file size and modification time
  (`runner.scan_fingerprint`).
- Reading handwriting again on Results (`--hwRecord`) reuses a sheet's `M`
  instead of straightening it again, but only while `scan` still matches the
  file: a scan replaced or edited after processing is straightened again, and
  so is every sheet of a record written before this change (no `scan`). The
  record itself is kept for as long as the results folder exists; a re-run
  writes a new one. Pictures and values are identical to straightening again
  (`tests/test_handwriting_boxes.py`).
