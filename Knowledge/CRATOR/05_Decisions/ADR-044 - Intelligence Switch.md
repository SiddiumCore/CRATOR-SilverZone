---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-04
tags: [crator, decision/adr, decide, marking-policy, results, export, edition/silverzone]
---

# ADR-044: Both readings of every Decide sheet; an Intelligence switch on Results; "normal|intelligent" cells

- Status: built and tested in source on 1-2 November 2026. **SilverZone edition only** (the Decide policy is
  in-house, ADR-040); not in `Update_this.md`.
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]]
- Amended 4 November 2026: the result files hold one reading (the switch's), no "|"; the switch is on for a new
  batch; **Save readings**; Light marks no longer greyed out with Decide (see the amendment below).

## Context

Owner, 1 November 2026: the "intelligence" (the Decide marking policy) should be applied when sheets are processed
and shown on the Results screen behind a switch, off by default: off shows the normal results, on the policy's
answers. The Excel file holds the normal answer, then "|", then the intelligent one: a light A and a dark B is
`AB|B`. His choices: the normal reading is **Flag if strong**; every answered question gets both (`B|B` too);
Excel, CSV and Access alike; the status, the flags and the grades follow the switch, and the Status column in the
files follows the normal reading.

## Decision

1. **One pass, two readings** (`src/engine/marks.py read_marks(..., normal=)`): under Decide the ordinary path of a
   question is exactly the "Flag if strong" path (the two differ only for Ignore it and Always flag), so for each
   question Decide answers the ordinary path also runs and its answer and statistics go to ``normal``. Decide's
   answers are returned as before.
2. **The sheet record** (`src/generic/runner.py`): with Second mark Decide, `values`, `issues`, `status`, `stats`
   and `light` hold the ordinary reading; `ai` holds the policy's `values` (the batch's `intelligenceColumns`:
   single-answer bubble questions, not a code's positions, `fields.intelligence_columns`), `issues`, `status`
   and `light`. `run.json` lists `intelligenceColumns` and stores the switch, `intelligenceOn` (false at first).
   Other Second mark settings read as before, one reading, no switch.
3. **Loading** (`runstore.load_run(output_dir, intelligent=None)`): the batch's switch by default; the chosen
   layer replaces values, issues, status and light; handwriting, corrections, duplicate and same-value checks and
   the status are then worked out the same way, so a reviewer's correction stands in both readings.
   `runstore.set_intelligence`, `POST /api/runs/intelligence`.
4. **Result files** (`export.table_rows(summary, sheets, intelligent)`): in `intelligenceColumns` the cell is
   `normal|intelligent` (`INTELLIGENCE_MARK`), empty when both are blank; Status, notes and Excel colours from the
   ordinary reading; Access is built from the CSV. The selected-sheets export does the same. The counts written to
   `counts.json` (run list, sidebar badge) follow the switch.
5. **Screens**: Results top bar **Intelligence** switch (only on a batch with `intelligenceColumns`); Evaluate
   grades the batch's reading (`load_run` default), records it in the result (`meta.intelligence`), shows
   **Normal answers** / **Intelligent answers**, and asks to grade again when the switch changed since grading.
   The template Test window shows the policy's answers, as before (what the template's setting reads).

## Validation

- The owner's batches, previous code (Decide, and the same template set to Flag if strong) against the new code,
  sheet by sheet: MBDL001 (2,727), EBSR002 with three templates (3 x 1,289), EBSR125/RBSR018 (990): the new `ai`
  layer equals the previous Decide record and the new ordinary record equals the previous Flag-if-strong record
  (values, issues, status, statistics) on all 7,584 sheets; a template set to Ignore it reads exactly as before
  with no `ai` layer. Reading time +1-2% (MBDL001 12.35 → 12.57 s). On EBSR002 with the owner's `ebsr0021278-2`
  the switch costs more: 4.86% fewer sheets a minute with 8 workers and 2.34% with 24 (bisect of 2 November 2026,
  [[Knowledge/CRATOR/05_Decisions/ADR-041 - Marker Repair and Upright Crop Check|ADR-041]]).
- MBDL001's files: 618 cells blank in the standard reading but answered by the rules (`|B`: a dot or light mark),
  and `CD|C`, `AB|B`, `B|ABCD` (three or more marks) and the like; Status: 580 Needs review (the policy's view: 46).
- `tests/test_intelligence.py` (11: one pass equals Decide alone and Flag if strong alone on the workbook bench;
  columns; review, corrections, files, selected export, API, grading follow the switch); the Decide, Results,
  drawer and grading suites; headless Edge on a copy of the MBDL001 run (switch, counts 580 → 46 to review, a
  sheet's Q22 `BD` → `B`, kept after reload, Evaluate's label, no switch on an older batch).

## Amendment (4 November 2026): one reading per result file, on at first, Save readings, Light marks with Decide

Owner, 4 November 2026: "the developers want that the excel will comprise only of intelligence and no "|" between
the answers. So for this the user can decide if he wants the intelligent answers or the pre intelligent asnwers.
Intellegence selected by default." All three files ("All three files"); the status and notes: "do what you think is
the best and would cause no problem"; Light marks with Decide: "Yes"; an export of both readings: "Yes, it can be
check boxes, which ones the user want". This replaces decision 4 and the "off at first" of decisions 2 and 5.

1. **Result files** (`export.table_rows(summary, sheets)`; `INTELLIGENCE_MARK` removed): one answer per cell, from the
   reading `load_run` gives, the batch's switch by default; `Status`, `Review Notes`, the `Error` column and the Excel
   colours are of the same reading, so a file never says "Needs review" for an answer it does not hold. The Excel
   **Run info** adds *Answers*: "Intelligent: by the marking rules (Intelligence on)" or "Standard reading
   (Intelligence off)" (`export.reading_info`; batches read once have no such line). CSV, Excel and Access alike; the
   selected-sheets export follows the switch too.
2. **On at first**: the runner stores `intelligenceOn: true` and counts the policy's statuses in `run.json`.
   Batches read before keep the switch they stored (false), and their old files keep `AB|B` until written again.
3. **Switching writes the files** (`POST /api/runs/intelligence` runs `build_outputs` for the files the batch has,
   with `keep_locked`): a file open in another program keeps its contents and is named in `fileWarnings`; Results
   says which files now hold which answers ("CSV and Excel now hold the intelligent answers.").
4. **Save readings** (Results top bar, two-pages icon, batches with `intelligenceColumns` only;
   `export.export_readings`, `POST /api/runs/export-readings`): check boxes for the answers (Intelligent, Standard)
   and the files (Excel, CSV), all ticked at first; each ticked pair is a new file `<batch> - Intelligent - <date
   time>.xlsx` / `<batch> - Standard - ...csv` beside the result files, which are not touched; never overwrites
   (`(2)`), and nothing is left behind when one file fails.
5. **Light marks with Decide** (`ReadingSettings`): no longer greyed out. The engine always applied the saved level
   with Decide (`build_tuning_config`): to codes (roll number, paper type, date) in both readings, to the standard
   reading, and to the rare question the rules cannot judge; only the screen hid it. A line under the levels says so;
   the collapsed summary shows both choices.

Later the same evening ([[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046]]):
the intelligent reading flags a second mark the policy leaves out though nearly as dark as its answer ("Multiple
marks: B kept; a lighter mark may also be an answer"), and a row the policy cannot judge keeps the ordinary
reading's flags; the standard reading reads drawer templates inside the printed circle and flags faint marks.

Validation: `tests/test_intelligence.py` (17: the files hold the switch's reading with its status, notes and colours;
a batch read once has no *Answers* line; selected export; Save readings (names, contents, corrections, ticked only,
never overwrites, errors, nothing left after a failure); a new batch read by the runner opens on with the policy's
counts and answers; the API switch writes the files and names one open elsewhere; the Save readings endpoint), the
web `ReadingSettings` test for Decide, Guide check, the full suite (11,459 passed); headless Edge against a private
agent on a new two-sheet batch: the switch on at first, Save readings (four boxes ticked, Save greyed out with no answers
ticked, one Standard Excel file written, its message), switching off and on ("CSV and Excel now hold the standard
reading.", stored, no `|` in the CSV), Light marks usable with Decide. Not measured again: reading time (the reading
did not change).
