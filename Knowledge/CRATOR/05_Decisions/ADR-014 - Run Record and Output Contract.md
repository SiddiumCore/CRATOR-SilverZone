---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, decision/adr, outputs]
---

# ADR-014 — Run record and output contract

- Status: accepted (replaces the fixed Silverzone CSV layout for generic runs)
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
| `sheets.jsonl` | runner | one record per sheet: `i, file, rel, path, folder, status, issues[], values{}, raw, stats, zones, light, M (original→page), size, t` |
| `template/` | runner | snapshot of the compiled template and its assets |
| `handwriting.jsonl` | Gemini/local handwriting worker | values per sheet path (+ uncertain columns, errors) |
| `handwriting.checkpoint.jsonl` | handwriting worker | append-only attempts (last wins); lets a stopped or failed reading resume without re-reading done sheets |
| `edits.json` + `audit.jsonl` | review UI | reviewer corrections and verified flags; every change audited |
| `evaluation.json`, `evaluation_result.json`, `evaluation_summary.json` | Evaluate | grading settings, full result, dashboard summary |

`src/generic/runstore.load_run` is the only reader: it overlays handwriting,
then edits, flags duplicate identity values batch-wide, and recomputes status
(`ok` / `review` / `error`). Parsed engine + handwriting layers are cached by
file signature, so a 50,000-sheet run reloads in ~0.2 s after the first parse
(~3 s) and an edit saves in ~0.4 s.

**User files** (`src/generic/export.build_outputs`), named after the output
folder (`<folder>.csv`, `<folder>.xlsx`, optional `<folder>.accdb`):

- Columns: `File`, then the template's output columns in template order, then
  `Status`, `Review Notes`, `Folder`, `File Path`.
- CSV: UTF-8 with BOM, every field quoted (Excel-safe; leading zeros kept).
- XLSX: colour-coded Results sheet (review/error/edited cells) + Run info sheet.
- Access: optional, default **off** (owner decision); same columns.

Issue codes: `multi`, `low_conf`, `incomplete`, `invalid`, `unread`,
`duplicate`, `icr_low`, `blank`, `no_markers`, `unreadable`. The review API's
`issueCounts` count sheets (a sheet with two multiple-mark questions counts
once), matching the filtered lists.

**Handwriting after the run** (`POST /api/runs/handwriting`): the run summary
carries a `handwriting` block (zones, engines, read, sheets, failed, missing,
updated; `runstore.handwriting_progress`), from which Results offers Read,
Continue (n left), Retry (n) or, in a menu, Read again (`again: true`: the
checkpoint is set aside and restored on failure or cancel; a sheet whose new
attempt fails keeps its earlier value). It always uses the run's template
snapshot, and afterwards rebuilds every result file the batch already has.

## Consequences and risks

- The Silverzone-specific CSV column names/order of v1.1.x are not produced by
  generic runs; the Silverzone built-in keeps the same field names (F001…,
  barcode and contact columns) so downstream sheets map easily.
- `.crator` must stay next to the outputs for review/grading; deleting it leaves
  plain CSV/XLSX only.

## Invariants

- The input folder is never modified (no marker/config copies).
- Every consumer (review, exports, evaluation) reads through `load_run`.
- Edits never rewrite `sheets.jsonl`.

## Validation

`tests/test_runstore.py`, `tests/test_generic_api.py::test_full_run_review_edit_export`.

## Related code and notes

`src/generic/runstore.py`, `src/generic/export.py`, `src/generic/assemble.py`,
[[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]].
