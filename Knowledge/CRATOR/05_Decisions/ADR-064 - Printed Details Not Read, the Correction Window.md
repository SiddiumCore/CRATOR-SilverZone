---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-22
tags: [crator, decision/adr, silverzone, printed-details, correction, results, export, drawer]
---

# ADR-064: Printed details are not read any more; a correction window checks them for writing

- Status: built and tested in source on 22 November 2026 (branch `wp-p`, on `launch` = `bb079b4`, the published 2.4.0).
  The check's detector is today's (ADR-055) behind one entry point; the accurate detector (WP-Q) replaces it there.
  Since 23 November 2026 (branch `int-250`, for 2.5.0) the entry point calls ADR-065's correction check (policy
  "corrections"; round 3's half-resolution check at its threshold 0.60 since the same day); a legacy window goes
  through it too, with its page picture as before.
  **SilverZone only**: not in `Update_this.md`.
- Supersedes in part ADR-055 (the printed values are no longer read; the check, its result and the Correction column
  stay) and ADR-061 steps 2 to 5 (nothing printed is read, so nothing is read once; "Do not read this value", step 1,
  stays).

## Context

The owner, 22 November 2026, after talking to the ERP's programmer: "we do not need to read handwriting on the printed
data, because that would be a redundancy. Rather, we only need the correction window. That means if there are any
correction on the names or school name or anything for that matter, our program should be able to inform in the Excel
in the correction column. ... This is including the barcodes printed data, classes and etc. We only need the
correction. But the correction should be accurately detectable. This means that we can remove those columns from the
template and the output Excel also." Asked, he chose: none of the printed values is read (Participant_Name_Printed,
Class_Printed, Section_Printed, Parent_name_Printed, Serial_No_Printed, Paper_Type_printed,
Subject/School_Code_Printed, Class/Sec/Serial_No_Printed, Subject_Printed; School_Name_Printed was not read already);
the handwritten contact box is read as before; Correction stays 1 or 0 (no column saying where). The three decoded
barcodes and every bubble field stay.

### Today's check, measured (phase 1, scratchpad only)

- Where it runs: inside the handwriting reading, only when the template has printed values (`handwriting.py`); with
  Handwriting Off Correction was blank. What it looks at: the printed-details zone minus the zones overlapping it and
  its `ignore` areas; on the owner's template that left out the school's name and city line (its own zone), the paper
  type's print (an ignore area), anything above y 120, and red ink on print.
- On the owner's three batches (7,117 aligned sheets) it marks MBDL001 99 (3.6 %), EBDL002 108 (5.5 %), EBDL004 157
  (6.5 %). Of 60 marked sheets looked at: 24 real corrections (struck and rewritten names, overwritten sections, forms
  filled by hand), 9 other deliberate writing (notes, codes written by hand, circles), 23 stray marks, 1 with nothing
  written (open print letters taken for a thin word), 3 not resolved.
- On 1,260 synthetic single-mark corrections drawn on 420 clean sheets (10 kinds x 10 printed details x 6 pens,
  re-encoded with the scanner's own JPEG tables; an unmarked twin of each sheet) it finds 46.7 %: the school's name
  6.4 %, the paper type 1.5 %, a single small letter 17 %, an overwrite 27 %, red ink 33 %; 1 of 420 twins marked. A
  rule prototype covering every printed detail reached 69 % at 2.6 % twin alarms. Hence a separate package (WP-Q)
  builds the accurate detector; this ADR builds everything round it.

## Decisions

1. **The correction window** (`src/generic/correction.py`; `fields.ZONE_KINDS` + `"correction"`,
   `fields._normalize_window`): a zone
   `{"kind": "correction", "rect": [...], "printBoxes": [{"name": ..., "rect": [...]}], "ignore": [[...]]}`. Print
   boxes say where each detail is printed (inside the window, else refused); areas left out outside the window are
   dropped (as before). It has no column (`zone_columns` -> []), no engine, no values and is never read; it is never
   sent to AI. A template with one has the Correction column.
2. **A printed-details zone of a template made before** (ADR-055: handwriting, `printed: true`, a box for each value)
   **is a correction window**: `correction.from_printed_zone` in `fields.normalize_zone` (so in every compile: runs,
   the drawer's Test, imports) and in `library._document` (so the drawer and every screen get the window; a save
   stores it so). Its values' boxes become its print boxes; labels and read-once ticks go. The owner's template copy
   (`final-template-copy`) needs nothing else.
3. **The check runs in the bubble reading** (`runner.SheetProcessor`: two lines; `CorrectionCheck.state`): on every
   sheet straightened, with the page -> scan matrix computed after `straighten_checked` (an upside-down turn folded in
   there by WP-R reaches it unchanged), the scan opened once more in colour (the bubbles keep their grey reading, so
   nothing they read changes). The record row gets `printedCheck`: `marked`, `clean` or `unchecked` (the check
   failed, or the scan could not be opened). A sheet not straightened has no key: `unchecked`. Both readings of a
   Decide batch share it (it is the row's).
4. **The Correction column** (`correction.sheet_state`; `runstore.load_run`, `overlay.overlay_base`, so the Results
   index, the finish's streaming writer and Export selected alike): `1` for `marked` (the note `pr_marked`, a note
   not a problem, as before), `0` for `clean`, blank for `unchecked` (`printedUnchecked`). **Handwriting Off no longer
   blanks it**: the check does not depend on the handwriting reading. `export.has_correction`: the column is there for
   a template with a window (`correctionWindow` in the summary) or a batch with printed columns (read before).
5. **One detector entry point**: `correction.correction_marks(crop, value_rects, ignore_rects, reference, prepared)`
   and `correction.correction_prepare(reference, shape, value_rects)`, today `printed_check.marks` and
   `printed_check.template_part` unchanged. Every check goes through them (the run, the drawer's Test). The inputs:
   the window's crop at one pixel per template unit (colour); the print boxes and the areas not looked at (the
   window's `ignore` and every other zone overlapping it) relative to the crop; the template picture's crop of the
   window. For a window made before (legacy) that picture is exactly ADR-055's (`reference.jpg`, white outside the
   page); for a `correction` window the parts outside the page come from `reference_full.jpg` (the black dot at the
   top right of the owner's sheets is print there).
6. **The drawer** (`model.ts` ZONE_TOOLS, `CorrectionWindowPanel.tsx`, `DrawerEditor.tsx`, `EditorCanvas.tsx`,
   `editor.css`): a tool **Correction window** (key `P`); its side panel lists the print boxes (name, **Redraw box**,
   remove, **Add print box**), counts the areas left out and says what the window does; print boxes are drawn and
   moved like a handwriting zone's value boxes (`innerBoxes`, `movedInnerBoxes`); it may overlap other items; its
   Column order shows Correction. The handwriting zone's "Printed details: check for corrections" tick, "Printed label
   to leave out" and "The same print on many sheets: read it once" are gone.
7. **Read once is switched off at its source**: nothing printed is read, so `PrintReuse.for_reading` is never reached.
   Removed now: the drawer's choice (`ReadOnceChoices.tsx`; "Do not read this value" moved to `NotReadChoice.tsx`),
   `lib/printedReadOnce.ts`, Settings > Printed values read once (a stored preference is dropped), the agent's
   `printedReadOnce` and the worker's `--hwReadOnce`, `POST /api/drawer/read-once`. The card scheduler is untouched.
8. **The owner's template** (`mbdl0012332`, Final_Template) is migrated by a script run by the task master after the
   release is signed (`migrate_owner_window.py`, in the WP-P work folder; dry run by default; `--apply` backs up with
   `library.backup` and saves over the revision read): z_printed becomes the window [0, 86, 1290, 378] (from above
   the school's name to the printed codes) with 11 print boxes (the nine values' boxes, the school's name
   [20, 106, 1174, 75], a parent's name's second line [860, 256, 290, 22]) and the strip under the paper type's
   barcode left out; the paper-type area left out before is looked at; z_5af653 (School_Name_Printed) deleted;
   `columns` and `layerOrder` lose the ten, `resultLayout` 80 -> 70 entries (Correction stays last), `resultTitles`
   unchanged, `resultHidden` dropped. It refuses anything else (already migrated, other columns, another layout).
9. **2.4.0 refuses the new template** ("Unknown zone kind 'correction'"), as a .zip, as template.json and with
   Replace: nothing written, no backup left (checked with 2.4.0's code). Accepted (task master, 22 November 2026):
   office PCs need this version before the template is imported.
10. **Old batches** keep their own template snapshot and columns: Results and a re-export show exactly what they
    showed (their printed values from `handwriting.jsonl`, their Correction from its rows' `marked`). Reading their
    handwriting again keeps their printed values and the check's verdict (`handwriting.carried_values` carries
    `marked`).

Rejected (phase 1): keeping the printed values as "Do not read" and hidden (their columns stay in CRATOR and the reader
still cuts them); reinterpreting a handwriting zone's values as print boxes (2.4.0 would silently read them again, the
school's name as a new column, its old check on the new geometry); the check kept in the handwriting reading
(Correction blank with Handwriting Off; a second full-page colour decode in a process whose threads share one GIL).

## Measurements

(This PC: i7-14700K, 28 logical processors, RTX 4060. The owner's batches MBDL001, EBDL002, EBDL004, read-only.)

- **The same verdicts through the new path**: `CorrectionCheck` with the owner's template as it is (a legacy window)
  against ADR-055's `PrintedCheck` on all 7,117 aligned sheets: 99 / 108 / 157 marked, 0 differences.
- **Whole runs, old against new** (a private agent, AI blocked, Offline handwriting, CSV and Excel; old = launch with
  the template as it is, new = this branch with the migrated template; card on for the three batches, card off for
  MBDL001):
  - every bubble answer, barcode, File, Folder and Error the same on every sheet; the ten printed columns gone (70
    columns); Correction from the bubble reading on every aligned sheet;
  - the contact box: 671 values of 28,552 differ (MBDL001 294, EBDL002 182, EBDL004 195; on MBDL001 the same 294 with
    the card on and off): the reader batches each sheet's lines by width, and without the printed lines the contact
    lines are batched otherwise (ADR-061: a line's reading depends on its batch). 610 of them are flagged unclear in
    both readings, 26 in neither, 12 only in the old, 23 only in the new; 212 + 135 + 142 differ in one character.
    Every one looked at on its crop (`contact_changes\` in the WP-P work folder): **better 253, worse 209, both wrong
    130, the same 79**; of the 38 not flagged in the new reading, better 16, worse 10, the same 11, both wrong 1. A
    common "worse": a full stop added at the end of a parent's name, on a small speck printed at the same place on
    many sheets. Flags alone changed on a further 178 values; Status changed on 24 / 24 / 27 sheets (both ways).
  - Speed: the table below.
- **Old batch re-export** (EBDL002 as processed by launch, copied): the result files rewritten by launch's code and by
  this branch: the CSV byte for byte the original in both; Excel 156,993 cells (2 worksheets) cell for cell (value,
  number format, fill); `load_run`'s sheets (values, issues, status, Correction blank) identical.

**Speed** (MBDL001, 2,727 sheets, a whole run through a private agent from the click to the result files written;
old = launch with the template as it is, new = this branch with the migrated template, its check made by the bubble
reading with today's detector; each run under `HEAVY.lock`, old and new interleaved; runs that overlapped another
team's work inside the lock are dropped, 10 of 29; the last 12 runs with a load sampler showing at most 5.1
processors of others' work, Windows, Defender scanning the run's files and the desktop, 2-3.5 on average):

| MBDL001 | old: runs (s) | old median | new: runs (s) | new median | faster |
|---|---|---|---|---|---|
| graphics card on | 82.8, 79.7, 81.5, 77.0, 79.5 | 79.7 s (34.2 sheets/s) | 45.8, 41.8, 40.3, 41.0, 41.3 | 41.3 s (66.0 sheets/s) | 1.93x |
| graphics card off | 104.5, 103.4, 102.7, 102.4 | 103.1 s (26.5 sheets/s) | 55.2, 53.0, 49.4, 50.1, 48.9 | 50.1 s (54.4 sheets/s) | 2.06x |

The offline reader reads 3.5 lines a sheet instead of 11.7 (phase 1: 76-79 ms of model time a sheet against
235-259 on one processor). The bubble reading now also opens each scan in colour and checks it (phase 1: 8 ms + 14-16
ms a sheet in a worker with today's detector); the accurate detector's cost is measured with it.

## Verification

- `tests/test_correction_window.py` (13): the zone (no column, print boxes inside, areas left out, unnamed boxes), a
  printed-details zone saved before (a window, never read, no column, never asked of AI; a raw snapshot a legacy
  window; one without a box per value stays handwriting), the library gives the window, the check's three verdicts,
  the one entry point (inputs as described above), a legacy window equal to `PrintedCheck`, `reference_full.jpg`
  beyond the page (legacy: white), `SheetProcessor` writes `printedCheck` (no key without a window), the Correction
  rules (with Handwriting Off too; a sheet not straightened blank; an old batch's rules), the streaming writer's
  overlay agrees, no window no column, an old batch read again keeps `marked`.
- `tests/test_printed_details.py` rewritten where it described reading (a printed zone is a window; never read nor
  asked of AI; the drawer's Test reads no printed value and marks a sheet from the bubble reading's verdict whatever
  the handwriting choice); old-batch fixtures (`test_overlay.py`, `results_index_batches.py`,
  `test_printed_details._seed`) keep the printed zone as the old version compiled it, as real old batches do.
- Read-once tests that need printed values read are skipped with the reason (deleted with the layer):
  `test_read_once_agent.py`, `test_read_once_card.py` (whole files), 5 tests of `test_print_reuse.py`.
- Web: `web/tests/CorrectionWindow.test.tsx` (4) replaces `PrintedReadOnce.test.tsx`; 137 + 9 web tests, `tsc` clean;
  Guide check clean (16 chapters, 654 ids).

## Next steps

- **The accurate detector** (WP-Q): replace the bodies of `correction_marks` and `correction_prepare`; nothing else
  changes. Done on `int-250` on 23 November 2026 (ADR-065, "Integrated for 2.5.0"). Then run the owner's three batches and the synthetic set (WP-P phase 1) through it.
- **Migrate the owner's template** with the script, after the release is signed; export it; office PCs updated first.
- **Delete the read-once layer** (unreachable): `src/generic/print_reuse.py`, `print_library.py`, `print_compare.py`,
  `handwriting.PrintReuse` wiring (`_reads_once`, `READ_ONCE_THREADS_PER_READER`, the `early` check and `reuse.*`
  calls in `run_handwriting_extraction`, its `read_once` parameter), `hw_card.READ_ONCE_GAIN` and the probe's gain,
  `EVERY_VALUE_READ`, the device record's `readOnce` / `sheetsEveryValueRead`, `print_reuse.with_read_once` /
  `record_read_once` (agent `app.py`, `api.py`), `fields` keeping `readOnce`, and their tests
  (`test_print_reuse.py`, `test_print_compare.py`, `test_read_once_*.py`). Also `handwriting.PrintedCheck` and
  `review._mark_printed` (no printed zone reaches them), `printed_check.clean_printed` / `without_label`.
- WP-R's upside-down turn: the check takes the matrix it gives; re-run the equality on upside-down sheets once merged.

## For the main CRATOR

Nothing to port: printed details and their check are SilverZone's. The generic CRATOR keeps "Do not read this value"
(ADR-061 step 1).
