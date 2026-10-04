---
type: architecture
status: current
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, architecture/gemini]
---

# Gemini contact pipeline

```text
discover sheet
  -> marker-align/crop lower contact band
  -> request structured four-field response
  -> validate and checkpoint per sheet
  -> retry failed/missing/corrupt/ambiguous legacy records
  -> merge by normalized, symlink-aware source path
  -> leave failed contacts blank
  -> finalize CSV and Access
```

Generic templates (ADR-011, ADR-013): the same pipeline runs per template
handwriting zone in `src/generic/handwriting.py` — each Gemini zone is cropped
from the original scan and the response schema has exactly the zone outputs as
keys; zones marked offline are read in the same process by the local PP-OCR
reader pool instead, with no network call. The Gemini key reaches the worker
only through the `GEMINI_API_KEY` environment variable, never its arguments.

Generic files and states (`.crator/`):

- `handwriting.checkpoint.jsonl` — append-only attempts, last attempt per sheet
  wins; only error-free attempts count as done (`load_checkpoint`). Before
  appending, `end_partial_line` starts a new line if a stopped reading left half
  a row, so the next row is not lost; readers skip a half-written line.
- `handwriting.jsonl` — the final rows `{path, rel, values, uncertain, error}`,
  written only at the end of a full pass and merged by `runstore.load_run`.
- **Stopped during processing** (Stop handwriting only, a crash): the agent's
  finaliser calls `keep_partial_results`, which writes the checkpoint's rows into
  the run record as `handwriting.jsonl` and copies the checkpoint beside it; the
  finished panel says how many sheets were kept, and Results continues without
  reading (or paying Gemini for) them again.
- **After the run** (`POST /api/runs/handwriting`, always with the run's
  template snapshot): sheets already read without an error are skipped; if only
  `handwriting.jsonl` exists it seeds the checkpoint. `runstore.handwriting_progress`
  reports `done`, `failed`, `missing` and `unsaved` (read by a stopped pass, not
  yet in the results), from which Results offers Read / Continue (n left) /
  Retry (n) / Read again.
- **`again: true`** copies `handwriting.jsonl` to `handwriting.jsonl.previous`
  and moves the checkpoint to `handwriting.checkpoint.jsonl.previous`; both are
  put back if the job fails or is cancelled. When it finishes,
  `keep_earlier_values` writes a sheet's last error-free earlier row back over a
  failed new one (and appends it to the checkpoint); the result reports `kept`.
- A finished post-run reading rebuilds every result file the batch already has
  (`build_outputs` with the requested formats plus any existing CSV/XLSX/Access),
  and an Access file that cannot be replaced is reported as a warning.

For Silverzone the four fields are `Parent_Name`, `Mobile_No`, `Email`, and `Whatsapp_Username`. Only the contact band is sent, reducing image use. The configured model is recorded in runtime configuration, not hard-coded into documentation as a secret-bearing object.

Combined mode is governed by [[Knowledge/CRATOR/03_Architecture/Process and Concurrency Model|Process and Concurrency Model]]. Standalone mode reuses durable successful checkpoints and retries only work that is not trustworthy. Cancellation is honored during request work, merge, and Access finalization; cancelling a post-run reading stops the worker's whole process tree. Solved problems: [[Knowledge/CRATOR/06_Challenges/Handwriting Reading Challenges|Handwriting Reading Challenges]].

Credentials follow [[Knowledge/CRATOR/07_Reference/Configuration and Secrets|Configuration and Secrets]]. A failed sheet is data-quality status, not a reason to discard successful OMR rows.

