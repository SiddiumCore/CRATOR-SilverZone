---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-14
tags: [crator, decision/adr, results, export, drawer, columns, templates, import]
---

# ADR-058: The column order is kept in the template and never undone by an older tab; ticks move columns together; columns can be left out of the result files; an import can replace a template

- Status: built and tested in source on 14 November 2026 (work package C of the owner's list of that day). Builds on
  ADR-052 (every result column in any order and under any title, Results and the drawer in step) and item 36 of
  `Update_this.md` (a column renamed in the drawer keeps its place).

## Context

The owner, 14 November 2026:

> 5.1 The order and the names set in the results folder should also reflect in the edit templates too. so that we can
> export the template with that sorted order and names of the columns.
> 5.2 While changing the column orders, user can tick the required columns and batch move it up and down for
> convenience. Also columns can be disabled in the column order, by ticking them so that they don't appear in the excel.
> 5.3 Also, we set a perfect order for our templates but now, when we will update the CRATOR, it will vanish, therefore
> in the template set this order and names.

What was found (phase 1, on private agents with copies of his template):

- Results' **Column order** with its box ticked (the default) does put the order and titles into the template, the
  drawer shows them, the exported file carries them and an import keeps them.
- **But an Edit template tab opened before that save wrote its old copy over it.** Its **Save** was enabled with no
  change, and the agent wrote the drawer's whole document with no check (`POST /templates` → `library.save`). The
  order, the titles and the Layers order were gone, the toast said "Template saved", and the next batch came out in the
  old order. CRATOR opens a browser tab on every start (ADR-053), so an old drawer tab beside a Results tab is the
  normal case. The same happened to any change made elsewhere: another tab, the designer, a script editing the file.
- A batch keeps its own order and its template keeps one for the next batches, and nothing said when the two differed.
  A batch made before the template's order changed had no way to take it.
- Every import made a new template ("Final_Template (2)"). The order set on an office PC stayed in the copy there, and
  his template, improved on this PC and taken to the office again, arrived without it. That is the "vanish" of 5.3; an
  app update itself never touches the templates (installer and updater keep `%APPDATA%\CRATOR`).
- His order was nowhere on this PC. No template, backup or batch record holds it, and the agent's log has no Column
  order save since 4 November. The screenshots (80 rows: the 72 columns of Final_Template and CRATOR's 8) were most
  likely taken on an office PC.

## Decisions

1. **The template is the truth for new batches; a batch keeps the order its files were written with.**
   - Results' box stays ticked by default. Its label now says everything it saves: "Also save this order, these titles
     and the columns left out in the template “Name” (Edit template, its exported file and the next batches; its Layers
     follow)".
   - Old batches are never rewritten by CRATOR (owner's ruling). When a batch's order, titles or left-out columns
     differ from its template's, Column order says so and offers **Use the template's order**: the rows from
     `GET /api/runs/template-columns` (`src/generic/template_order.py`, read only). **Save order** writes them.
2. **A template is never overwritten by an older copy.**
   - Every template has a `revision`: the first 16 hex characters of the SHA-256 of its file
     (`library.file_revision`, in every summary). Any write changes it, whatever it does to the file's time.
   - The drawer sends the revision it read (`baseRevision`). `library.save(..., base_revision)` compares it under the
     library lock; a template saved since answers 409 `template_changed` (`agent/template_saves.py`) and nothing is
     written.
   - Without `baseRevision` (older pages, the designer) a save writes as before.
   - **A document and its revision come from one read** (review 3, F3). `GET /api/templates/{id}` read the document,
     then its summary and revision apart; a save in between gave the tab the old document with the new revision, and
     its next save wrote the old column order back (8 of 300 racing reads). `library.load_with_summary` reads the file
     once under the library lock and hashes those very bytes; `summary` and the list do the same.
     - A save answers with the revision of what it wrote, read back under the lock. If another program wrote over the
       file at once, it answers `written-over-since`, a revision no file has, so the tab's next save is refused and
       combined.
     - The Results screen's template save reads with `load_with_summary` and writes only over that revision. If the
       template was saved at the same moment, the order is saved for the batch and the answer says to save it again
       for the template.
   - Rejected:
     - a lock on the template: it gets stuck after a crashed tab and blocks Results;
     - "last save wins with a warning": it still loses work;
     - the file's time: a restored backup keeps an old time.
3. **The drawer combines, or asks** (`web/src/editor/templateSaves.ts`, `web/src/lib/templateMerge.ts`).
   - **Column names tie the boxes to the column order** (review 3, F4). A rename in one tab (the boxes) merged with
     an order saved on Results that named the old column: the agent dropped the stale name, and the renamed column was
     written untitled, at the end. When one side changed the names of the columns its boxes make and the other side
     changed the column order:
     - an unambiguous rename (two names swapped too) is carried into that order (`withRenamedColumns`), as the drawer
       carries its own;
     - a box added or removed, or a rename that cannot be told apart, is a conflict;
     - boxes deleted and drawn again under the same names (new ids) against a Layers order arranged on the other side
       is a conflict too: `layerOrder` names boxes by id.

     A box moved, with no name changed, still merges.
   - **Groups that refer to each other are combined only as one side saved them** (14 November, the task master's
     rule after review 3). `LINKED_GROUPS` in `templateMerge.ts`:
     - **the sheet and the boxes**: the boxes were placed on the sheet as it was. A new page size, alignment step,
       processing size or picture on one side with ANY change to the boxes on the other is a conflict: a person looks
       at the boxes on the new sheet;
     - **the design and the boxes**, **the design and the sheet**: a designed template's boxes and sheet are made from
       its design (`src/design/compile.py`).

     The rule: what the merge makes of such a pair must be what one of the two sides saved (what the other side changed
     of the two, this side left alone or changed the same way). The same box change on both sides, with a new sheet on
     one, still merges.
   - **A new picture can leave `template.json` as it was**: the rectangle of `reference_full.jpg` is the scan clipped
     to the page plus a margin, the same for most scans of one sheet. So the summary has `pictureRevision`, a hash of
     the bytes of `reference.jpg`, `reference_full.jpg` and `omr_marker.jpg` (read again only when a file's size or time
     changed). The drawer keeps the value it read (`basePicture`), and its own new sheet counts as a change to the
     sheet. Without the value (an older agent), a new sheet in the tab still counts, and the pictures are not compared.
   - **The other pairs are independent**, checked in the code:
     - the reading settings name no box or column: `review` holds the unclear-mark margin, light marks and second mark;
       `validation` is "standard" or "legacy"; `handwritingInstructions` is free text;
     - the name and description name nothing (the designer shows `crator.name`, not the design's own);
     - the column order does not depend on the sheet, the reading settings or the design. A design that makes other
       columns changes the boxes too, and the column-names rule applies.
   - A tab with **no unsaved changes never writes**: its Save, and coming back to the tab (focus or visibility),
     reload the template as saved when it changed ("Template reloaded"); otherwise Save says "Nothing to save".
   - With unsaved changes, on 409 the tab reads the template again and merges three ways against the document it
     read, by groups of keys that change together:
     - the column order: `columns`, `layerOrder`, `resultLayout`, `resultTitles`, `resultHidden`;
     - the boxes: `fields`, `zones`, `groups`;
     - the reading settings: `review`, `handwritingInstructions`, `validation`;
     - the name and description;
     - the sheet and its picture: `pageDimensions`, `preProcessors`, `processing`, `reference`, `referenceFull`;
     - the design: `design`, `source`.
   - The keys the agent writes on every save (`id`, `updated`, `created`, `schema`, `builtin`) and the engine blocks
     it compiles from `crator` are taken from the saved template. A legacy template's engine blocks are its own data
     and are never merged.
   - A group only one side changed is taken from that side. The same change on both sides is fine. A group both
     changed differently is a conflict, and so is **any change to a key in no group: what cannot be classified is
     never merged**.
   - No conflict: the combined template is saved against the revision just read, with "Kept what was changed somewhere
     else meanwhile: …". If it changed once more meanwhile it is combined again, at most three times.
   - Conflict: nothing is written, and **This template was changed somewhere else** names the parts ("the same part,
     or parts that belong together, such as the boxes and the sheet they sit on"), with three choices:
     - **Reload**: this tab's changes are lost;
     - **Save mine anyway**: the dialog names what is lost;
     - **Cancel**.
   - Edits made while a combined save is in flight keep the tab one revision behind, so the next Save combines again
     instead of dropping the other side's changes.
4. **Ticks and moves (5.2).**
   - Each row of Column order has a tick box.
   - **Up** and **Down** move each ticked column past the unticked one beside it. The ticked ones keep their order and
     gather at the edge when pressed again.
   - **To top**, **To bottom** and **To row** with a number put the ticked ones together.
   - Shift-click ticks a range, and **Tick all** ticks everything. The range starts from the last ticked row where it
     is now, after a move too (review 3, F13b: `shiftRange`, by key). Dragging a ticked row drags all ticked rows.
     Alt+Up and Alt+Down move the ticked rows, or the focused row when none is ticked.
   - The line under the list says where the columns went (aria-live).
   - Pure functions in `web/src/lib/columnMoves.ts`.
5. **Left-out columns (5.2).**
   - Any column can be left out of the result files: its eye button, or **Leave out** / **Put back** for the ticked
     rows, or **Put all back**.
   - Owner's decision: left out of **CSV, Excel and Access alike**, so the three always match. Inside CRATOR it stays:
     the sheet table shows it with its heading struck through, "In the result files" shows CRATOR's own columns
     struck through, and grading, review and AI use it as before.
   - Stored as `resultHidden: {"columns": [names], "fixed": [keys]}` in `run.json` and in `crator`, **beside**
     `resultLayout`, not inside it. 2.3.3's `clean_layout` drops layout items it does not know, which would move
     columns; a separate key is ignored there and kept on save. Proven both ways with the 2.3.3 code.
   - A left-out column keeps its place in the order and follows item 36's rules: a rename in the drawer carries it
     (`withRenamedColumns`), a removed column drops out (`hidden_for` in `normalize_crator`), and an added column is
     written.
   - **One filter**: `export.visible_layout(summary)`, used by `table_rows` (CSV, and Access, which is built from the
     CSV) and by the Excel writer, which takes each column's role from that same list. Error stays a number,
     Correction stays a number or blank, Status and Handwriting To Check keep their colours. Export selected and Save
     readings go through `table_rows` too.
   - It is a function of the batch record only (its columns, layout and left-out columns), never of its sheets.
     ADR-056's writer (`finish.write_result_files`, which streams the sheets in chunks through `table_rows`) works it
     out **once per write** and passes it to every chunk (`table_rows(summary, sheets, layout)`). Its Excel
     continuation sheets ("Results (2)", ...) carry the same header, so the filter holds on every worksheet.
   - Guard rails:
     - **everything left out**: refused ("Keep at least one column in the result files.", in the dialog and as 400
       from the agent);
     - **File, File Path and Folder all left out**: a warning;
     - **Handwriting To Check names only columns in the files** (review 3, F10, the task master's ruling): a
       handwriting or boxed-character value left out cannot be checked there, so it is not named. Status and Review
       Notes stay as CRATOR has them.
       - The rows of Column order mark such columns (`toCheck`), and leaving one out says "Its unsure values will then
         not be listed in Handwriting To Check …".
       - "In the result files" (`fileColumns.ts`) is in step.
       - EBDL002 with Email and Mobile left out: 925 rows named one of them before, 0 now.
     - **Error, Handwriting To Check or Correction left out**: allowed with a warning on the row (SilverZone: the team
       finds the sheets to fix by them);
     - **title clashes** are still checked over all columns, so putting one back never breaks Access.
6. **Import: Replace or Keep both** (owner's ruling: in scope).
   - Importing a template whose name one of the user's own (not built-in, not locked) templates has asks first
     (`onExisting=ask`, 409 `template_exists`): **Replace (a backup is kept)**, **Keep both** or **Cancel**.
   - Replace puts the imported template in place of that one and **keeps its id**, so batches and the Process screen
     keep pointing at it.
   - Replace is **all or nothing** (review 3, F5). Deleting the old files one by one left a template that no longer
     loaded when one of them was held open, a thumbnail being shown for example. The steps:
     1. A whole copy of the old one goes to `template-backups` (`<id> before import (<date time>)`); if the copy
        cannot be made whole, none is left and nothing changes.
     2. The new template is made complete in `<id>.importing-<n>` beside the old one and proved to load with the
        reading engine.
     3. The swap renames the old folder to `<id>.replaced-<n>`. A file held open makes this rename fail, with "“Name”
        could not be replaced: one of its files is open in another program. Close it and try again; nothing was
        changed."
     4. The new folder is renamed to `<id>`; if that fails, the old one is renamed back.
     5. The old folder is deleted (its copy is the backup).
   - If CRATOR stops half-way, `library.repair()` puts it right when the agent starts. A `.replaced-` folder goes back
     to `<id>` when `<id>` is not there (the old template, exactly); otherwise it, and any `.importing-` folder, is
     deleted.
   - A normal save that meets a file held open changes none of the template's files and names the file
     ("… is open in another program. Close it and try again; nothing was changed."), instead of half the files new
     and a 500.
   - Without `onExisting` the import works as before (a new template, " (2)").
7. **His order in his template (5.3) is a prepared script, run by the integration step** (owner's ruling): rows 14-50
   are F013-F049 in number order, nothing left out, Final_Template (`mbdl0012332`) only. The script is
   `apply_owner_order.py`, in the WP-C work folder.
   - **Without School_Name_Printed** (the owner, 14 November 2026: removed from his template, because his ERP knows
     the school from the barcode): his order is 79 columns, everything else in place.
   - It works whether the box is removed before or after it runs. Removed after: until then the column is written
     after Subject_Printed; removing the box then gives exactly the 79.
   - It does what Results' template save does: `columns`, `layerOrder` (`layers_for_columns`), `resultLayout`
     (`for_template`), `resultTitles` (`titles_for`).
   - It refuses when the template's columns are not his 71 (with or without School_Name_Printed), or when the
     resulting header is not his order.
   - It backs up with `library.backup` and saves only over the revision it read (`load_with_summary`).
   - Dry run (the default) on the live template, read only: only `columns`, `layerOrder`, `resultLayout` and
     `resultTitles` change, shown for the template as it is and for it once the box is removed.
   - Applied to copies, the box removed first and the box removed after: an 8-sheet batch (4 workers) wrote exactly
     his 79 columns each time.

## Consequences

- With nothing left out and the order unchanged, the result files are what they were. On EBDL002 (1,986 sheets),
  launch and this code gave:
  - **the same files rebuilt from one record with handwriting**: the CSV byte for byte, every Excel part except
    `docProps/core.xml` (the creation time), and every row of the Access table;
  - **the same output from two fresh runs with handwriting off**: the CSV byte for byte and the Results sheet's XML.
- The API answers are unchanged when nothing is left out: a row of `resultColumns` gets `"hidden": true` only when left
  out.
- **2.3.3 and this version together**:
  - a template written here keeps its order, titles and left-out columns through a 2.3.3 import and save;
  - 2.3.3 writes every column, in the order and under the titles;
  - a 2.3.3 template opens here unchanged, with the same header.
  - 2.3.3's designer, saving a design again, drops `resultHidden`. It keeps only `resultLayout` and `resultTitles`;
    a drawn template like his is not affected.
- The office PCs need this version for left-out columns; for the order and titles, 2.3.3 is enough. 2.3.2 has neither.
- A drawer save from a tab that has no unsaved changes no longer writes; it used to re-save the same document.
- No telemetry change; no licence check (nothing here reads sheets).
- **Save order is a job (after ADR-056).** Results sends `/api/runs/columns` with `background: true`.
  - The order (batch, and the template when the box is ticked) is saved in the request. The answer carries ADR-056's
    files job (`start_files_job`; its label is "Result files of <batch> in the new column order").
  - The dialog closes, and the files are written by the finish process with progress on **Save result files**
    ("Writing 54,000 / 1,09,080"). The screen follows the job with `lib/finishJob.ts` `followFilesJob`, the same
    follower Save result files uses.
  - A job that fails leaves the saved order in place and says so: "Column order saved; the result files were not
    written: <reason> The new order is kept: click Save result files to write the files in it." The summary's
    `finish` says failed.
  - When this batch's files are being written already (another window), the order is saved and the answer says
    `busy` ("... When that ends, click Save result files to write them in the new order."), not a 409 that would read
    as "not saved". **Column order** waits while this window writes the files.
  - Without `background` the request writes the files itself, as before (older pages, the tests).

## Verification

- **Python** (all pass):
  - `tests/test_result_columns_left_out.py` (18):
    - the rules;
    - a template keeps only its own columns;
    - **92 sets of left-out columns**: the CSV and the Excel workbook equal the full ones with exactly those columns
      taken out, cell by cell (value, number or text, colour), so every role stays right wherever the columns stand;
    - nothing left out gives the same bytes;
    - the agent's batch files and listing; refusals;
    - Export selected;
    - the real Access table (built and read in its own process);
    - the template; Use the template's order; a template that is gone;
    - a real processed batch takes its template's left-out columns;
    - **ADR-056's streaming writer**, four sets of left-out columns on a moved layout, past Excel's row limit (three
      Results worksheets): the CSV and every worksheet equal the full ones with exactly those columns taken out, cell
      by cell;
    - Save order as a job: the files are written with the columns left out; a job that fails keeps the saved order
      (the summary's `finish` says failed) and Save result files writes the files;
    - an order saved while another job writes the files says `busy`.
  - `tests/test_template_saves.py` (12):
    - the revision;
    - a stale copy refused with nothing written;
    - a save without a revision as before;
    - the owner's case (a Results order not undone by an older tab);
    - the library check under its lock;
    - import ask / keep / replace (id kept, backup with the old bytes, the order arrives);
    - Replace only a same-name, non-built-in template;
    - a failed replacement leaves the template as it was;
    - export / import across two template folders.
  - `tests/test_eval_design_api.py` (+1): the designer keeps `resultHidden`.
- **Web** (`web/tests`, 72; 48 before):
  - `TemplateSaves.test.ts` (11): the save flow against a fake agent (combined and saved against the new revision,
    the conflict with nothing written, the revision a file cannot have, other errors, a clean tab; a new sheet in the
    tab or saved elsewhere against moved boxes, and against a column order);
  - `ColumnMoves.test.ts` (7, including 2,000 generated lists);
  - `TemplateMerge.test.ts` (8): the owner's case, overlap, the same change, unclassified keys on either side, agent
    keys, legacy blocks, key order, and **20,000 generated three-way cases**. The invariant: when it merges, every key
    either side changed has that side's value and untouched keys are as they were; when it refuses there is a real
    overlap or an unclassified change; both outcomes occur thousands of times.
  - plus cases in `ResultColumns`, `RenamedColumns` and `FileColumns`.
- **Headless Edge** on two private agents with copies of his template and 8 MBDL001 sheets (31 checks):
  - ticks, Shift-range, To bottom, the keyboard;
  - Leave out and the eye, with the team warning; everything left out blocked;
  - Save, the CSV and Excel headers, Error a number, the template;
  - the sheet table and "In the result files" marked;
  - a fresh drawer and the explainer;
  - stale tabs: a clean one reloads and writes nothing; a moved box is combined with a Results order; an overlapping
    order opens the dialog (Cancel, Save mine anyway); a clean tab reloads on focus;
  - Use the template's order on an older batch;
  - import on the office agent: Replace (same id, the order arrives, the old file in template-backups, no "(2)") and
    Keep both.
- **Compatibility** with the 2.3.3 source (c209e1f, a temporary worktree), both directions: 10 checks.
- **Review 3** (F3, F4, F5, F10, F13b), each first as a test that failed:
  - F3: the race through the agent, 300 racing reads on real threads, a save's own answer, the Results save;
  - F5: a file held open, a hold released half-way, a stop at each step and the repair at the next start (also
    through the agent), a normal save and a new picture held, a half backup;
  - F4: the reviewer's cases, and 6,000 generated cases of renames, added, removed and moved boxes against
    column-order changes;
  - linked groups: a test for each of the 15 pairs of groups (3 conflicts, 12 independent, both directions), every
    part of the sheet, a picture-only change, boxes drawn again under a Layers order, and 8,000 generated cases of a
    sheet change against box changes (always asked) with controls (independent changes, the same box change on both
    sides: merged as saved). The 20,000-case test now has pictures in half its rounds and checks that a merged linked
    pair is as one side saved it; `tests/test_template_saves.py` (+3) for `pictureRevision` (a new picture, the agent's answer, a picture landing while the template is read);
  - F10: Python (three files), web and headless;
  - F13b: web and headless.

## For the main CRATOR

Port, in this order:

1. **The template revision and the drawer's safe save.** Port `library.file_revision`, the `revision` in the summary,
   `save(..., base_revision)` and `TemplateChanged`, `agent/template_saves.py` and the `baseRevision` of
   `POST /templates`, then `web/src/lib/templateMerge.ts`, `web/src/editor/templateSaves.ts` and
   `TemplateConflictDialog.tsx`. In `DrawerEditor.tsx`:
   - `showSaved` and `takeSaved`;
   - `baseRevision` and `dirtyRef`;
   - a clean tab's Save reloads;
   - the focus check;
   - `savedAs` keeps the tab one revision behind when edits were made during a combined save.

   The main CRATOR's drawer has the same bug (it has the same Save and the same Results template save). Same tests.
2. **Ticks and group moves** (`web/src/lib/columnMoves.ts`, `ColumnOrder.tsx`): shared code.
3. **Left-out columns.** `result_layout` gets `clean_hidden`, `hidden_for`, `is_hidden` and `visible`. Then:
   - `export.visible_layout` in `table_rows` and `write_xlsx`, worked out once per write by the streaming writer
     when ADR-056 is ported. The main CRATOR's `write_xlsx` still finds Status by position (item 32): take roles from
     `visible_layout`.
   - Save order as ADR-056's files job (`background`, `busy`, `followFilesJob`) once that is ported; before, inside
     the request.
   - `runstore.set_result_layout(..., hidden)` and `check_hidden`;
   - `normalize_crator`, the runner, `api_design`, `/runs/columns` `hidden`, and `resultColumns` `hidden`;
   - the web: `layoutRows`, `hiddenOf`, `cleanHidden`, `withRenamedColumns`, `fileColumns`, the Results header mark
     and `LayerColumns`.

   The main CRATOR has no `Error`, `Handwriting To Check` or `Correction`: leave out `TEAM_COLUMNS` and those test
   cases. It has no `result_files.py`; the filter does not need it.
4. **Use the template's order** (`src/generic/template_order.py`, `GET /runs/template-columns`, the dialog's offer).
5. **Replace on import** (`library.same_name`, `backup`, `_replace`, `import_file(on_existing, replace_id)`, the
   endpoint's `onExisting` and `replaceId`, `ImportReplaceDialog.tsx`, `TemplatesPage.tsx`).

SilverZone only: the owner's order in his template (`apply_owner_order.py`), and the warnings about Error, Handwriting
To Check and Correction. Mac: shared code; add a `mac_updates.md` entry for the Column order window (ticks, Shift-click,
Alt+arrows, the eye) and the conflict dialog until checked on a Mac. No licence or telemetry change.
