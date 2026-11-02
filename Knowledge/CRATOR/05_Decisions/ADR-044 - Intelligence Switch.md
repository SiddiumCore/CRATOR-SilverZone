---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-02
tags: [crator, decision/adr, decide, marking-policy, results, export, edition/silverzone]
---

# ADR-044: Both readings of every Decide sheet; an Intelligence switch on Results; "normal|intelligent" cells

- Status: built and tested in source on 1-2 November 2026. **SilverZone edition only** (the Decide policy is
  in-house, ADR-040); not in `Update_this.md`.
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]]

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
