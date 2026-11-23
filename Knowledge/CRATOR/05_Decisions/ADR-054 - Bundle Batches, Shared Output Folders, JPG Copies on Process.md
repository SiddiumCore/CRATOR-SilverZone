---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-23
tags: [crator, decision/adr, silverzone, process, output, bundles, compression]
---

# ADR-054: Batches named after their bundles, shared CSV / Excel / Access folders, JPG copies on the Process screen

- Status: built and tested in source on 11 November 2026. **SilverZone only**: not to be ported, and at the owner's
  word not in `Update_this.md` ("All these will not be included in the Update_this.md").
- Builds on ADR-026 (the run and its record), the JPG compressor of the Tools screen and the CPU budget
  (`agent/cpu_budget.py`).

## Context

The owner, 11 November 2026:

1. "the compress scans to jpg programmes will be in the mean process tab that can be selected and not in the tools
   anymore Only in Silverzone crator."
2. "when compressing a folder it could have multiple subfolders So a folder will be created in output by the name of
   compressed files, in that each subfolder is automatically created from the input, workers should be automatically
   assigned to this operation so that it can work parallely beside the OMR checking."
3. "in the output folder This CSV Excel and Access folders should automatically be created when selected in the output
   section."
4. Naming: SilverZone bundles sheets by subject; `MBDL001` is Mathematics (M), bundle (BDL), number 1. One input
   folder holds bundles of several subjects, not always in sequence; the CSV, Access and Excel are named after them,
   for example `E2-E4_E8-E9_E15-E17_M3_M5-M7`, "this helps us keep track of which bundle is scanned and which is not".
   "The output will have the first letter of the subfolder as subject".

Asked before building (11 November 2026), he chose: **shared folders** (one CSV, Excel, Access and Compressed Files
folder in the output folder, every batch adding its files; CRATOR's working copy of each batch in a Batches folder),
**ask each time** when the same batch is processed again (replace, or keep both as "(2)"), **refuse to start** when a
folder is not a bundle (or sheets lie outside the bundle folders), and a **compress-only** choice on Process.

## Decisions

1. **The batch's name** (`src/generic/bundles.py`). A bundle folder's name is exactly the owner's scheme: the
   subject's letter, `BDL`, an optional space, `-` or `_`, then the number, in any case (`MBDL001`, `ebdl017`,
   `MBDL-7`; not `Part 1`, `Day 2`, `M5`, `MBDL005 (2)`, `Rescan`, `1. Input`: a looser first rule took `Part 1` for a
   bundle "P1", which would have named a batch wrongly without a word). The bundles are the folders directly in the
   scans folder that hold sheets (the run's own `discover_sheets`); a bundle may hold folders of its own. Name: subject
   letters in alphabetical order, numbers ascending without leading zeros, consecutive numbers as a range (`E2-E4`, two
   in a row too: `E8-E9`), groups joined by `_`; a bundle given twice counts once. A scans folder that is a bundle
   itself, with its sheets in it or in folders that are not bundles (`Part 1`), is that one bundle (`MBDL005` -> `M5`).
2. **Refused, with the reason**: a folder that is not a bundle (named, three at most, then "and N more"), sheets lying
   in the scans folder beside bundle folders, a scans folder with loose sheets that is not a bundle itself. The Process
   screen shows it before Start (Start is off); the agent refuses the run (400) before anything is made.
3. **Where the files go** (`src/generic/result_files.py`): `<output>/CSV/<batch>.csv`, `Excel/<batch>.xlsx`,
   `Access/<batch>.accdb` (a Jet 4 `.mdb` since 23 November 2026: addendum below) (and its
   `_ACCESS_EXPORT_WARNING.txt`), each folder made when its type is first written; the
   record (`.crator`, zone images, grading files by default) in `<output>/Batches/<batch>`; JPG copies in
   `<output>/Compressed Files/<bundle folder>/`. The record says `"resultFiles": "shared"` (the worker's
   `--resultFiles shared`); every reader and writer of result files asks `result_files` (`result_path`,
   `present_kinds`, `output_root`), so a batch processed before keeps its files beside its record and is read and
   written as before. The batch's name stays its record folder's name (`export.result_stem`). Exports of selected sheets
   and **Save readings** go to the CSV and Excel folders; **Open folder** on Results and Process opens the output folder.
4. **The same batch again**: `GET /api/batches/plan` (input, output) gives the name, the problem, and what is there
   under that name (the record, or only result files) with the first free copy name (`E2_E4 (2)`: free among Batches,
   CSV, Excel and Access). The Process screen asks each time: **Keep both: save as "E2_E4 (2)"** (main button),
   **Replace it**, **Cancel**. The run is started with `bundleLayout` and `batchName`; the agent checks the scans folder
   again and refuses a name that is neither the batch's own nor a copy of it (409: "The scans folder now holds the
   bundles ..., not ..."). Replacing keeps the old record once in `.crator.prev`, as before.
5. **JPG copies on Process** (`compressJpg` on the run, `bundleLayout` on `compress/start`): two ticks, **Read the
   sheets** and **Compress scans to JPG** (at least one stays on; both remembered). With the reading, the CPU budget
   keeps its JPG workers (`jpg_worker_reserve`, 4 on most computers) and the bubble workers are reduced by as many
   (beside offline handwriting no longer: the note of 23 November 2026 at the end);
   alone, every processor but one, at most 8 (`compress_only_workers`). Same compressor as before (fits 1440 x 810,
   quality 50, DPI kept, never half-written). Copies keep each bundle folder; a scans folder that is a bundle itself
   puts every copy under its name (`bundles.copies_layout`: `under`), any other puts the scans lying in it in a folder
   of its name (`loose_into`). A scans folder inside Compressed Files is refused. A compression that cannot start beside a started run is reported,
   not a reason to stop the reading. The Process screen shows a **JPG copies** panel (progress, "N at a time", Stop of
   the copies only, Open); the start bar's Stop stops both.
6. **Not one of CRATOR's own folders** (added the same night, after the owner's first run): the output folder cannot be
   a batch's record or its backup (`.crator`, `.crator.prev`, `.crator.new`), nor an output folder's Batches, CSV,
   Excel, Access or Compressed Files folder, nor a folder inside them (`result_files.output_folder_problem`; the plan's
   `outputProblem`, the run and compress-only refuse with 400, nothing is made). The owner's run went into
   `Output\.crator.prev`: he had deleted `Output\.crator` and `.crator.prev` a minute before, and the Windows folder
   window returns the folder highlighted in its list, so it returned that (no longer existing) folder and the run made
   it. The Guide says to click an empty spot before **Select Folder**.
7. **Tools** keeps only the file name check; JPG compression stays there only when an older agent (without
   `processCompress`) is connected. The Replace / New dated folder choice is not shown with `bundleLayout` (the batch
   name replaces it). The default output folder is `Downloads/CRATOR Results` itself.

## Consequences

- The output folder's CSV folder lists every batch by its bundles; JPG copies are made while the sheets are read.
- A scans folder must be organised in bundle folders to be read; compression alone works on any folder.
- On Windows the path of `<output>/Batches/<batch>` must stay under 180 characters (said with the batch's name): a
  batch with very many scattered bundles needs a short output folder path or fewer bundles at a time.
- SilverZone's result-file code now differs from the main CRATOR: a later `Update_this.md` item that touches result
  files must say how it is done there (the main CRATOR has no `result_files.py`).

## Validation

`tests/test_bundle_batches.py` (69: CRATOR's own folders refused; the owner's example and his input folder, what is a bundle folder (`Part 1`, `Day 2`
and `M5` are not), a bundle folder chosen with its parts, the refusals,
both layouts' paths, writing to the type folders, the Access warning beside the database, exports of selected sheets,
copy names, the compressor's folders; through the agent: the plan, a real run on the sample sheets into the shared
folders and again as a copy, a stale name refused, a folder that is not a bundle refused before anything is made, JPG
copies with the run (the reserve's workers) and alone, the folders refused). The full suite passes (11,742 passed, 9
skipped, 2 xfailed): its first run caught older tests whose Access stand-ins take only the CSV path, so the database
path is passed only when it is not beside the CSV (an older batch's Access file is made exactly as before). Web tests
pass; `tsc` clean. Headless browser on a private agent with AI blocked (32 checks: both ticks, the batch line,
the Ready list, a run with copies, keep both, replace, a folder that is not a bundle, copies alone, Results finding the
files, Tools without compression). Guide: Process, Getting started, Tools, Results, Reference, Settings and
Troubleshooting updated; five screenshots retaken (`tools/guide/cap_process.py` now uses bundle folders), the Tools
compression shot removed.

## Addendum (23 November 2026): the Access file is a Jet 4 `.mdb`

- **Owner:** "Our ERP wants mdb file for Access and not accdb, can you make that little change and push again?" Always
  `.mdb`, no setting; SilverZone only (not in `Update_this.md`); into a rebuilt 2.5.0 (not published yet). The
  text-import fix below is generic and is `Update_this.md` item 47 (commit `cfb9862`, one line).
- **Format.** Access 2002-2003 (Jet 4). Both Access.Application ways create the database with
  `NewCurrentDatabase(path, 10)` (acNewDatabaseFormatAccess2002), ADOX over ACE with `Jet OLEDB:Engine Type=5`. Every
  way's file is checked before it is published (`access_export.jet_version`: "Standard Jet DB" at byte 4, version
  byte 1 at 0x14); a file that is not Jet 4 is refused and the next way tried, so an `.accdb` is never published under
  an `.mdb` name. Measured on this PC (Access 16, ACE 16): all three ways make `00 01 00 00 "Standard Jet DB" 00 01`;
  ACE reads them as engine type 5 (Jet 4.0). The `.accdb` of before: `"Standard ACE DB"`, version byte 2, engine type 6.
- **Names.** The kind keeps the key `accdb` inside CRATOR (saved settings, the screens' calls, `files.accdb`,
  `--formats`; `mdb` is taken as the same); only the file changed: `Access/<batch>_<count>.mdb` (`M1_2727.mdb`), the
  temporary `.<name>.<id>.tmp.mdb`, the warning `<name>_ACCESS_EXPORT_WARNING.txt` as before
  (`result_files.SUFFIXES`, `old_access_path`, `existing_result_paths`).
- **A batch from before (its `.accdb`).** Listed (`batch_files`, so "already in the output folder" asks as before),
  counted (`present_kinds`, so every rewrite of its files includes Access), shown and opened by Results (**Open Access
  database** opens the `.mdb`, else that `.accdb`). The next time its files are written with Access (Save result files,
  a column order, a handwriting reading, the Intelligence switch, a Google batch's answers), the `.mdb` is written and
  then the `.accdb` of the same name is removed: it is the file CRATOR wrote for this batch and held its previous
  results, which a new `.accdb` replaced before 23 November in the same way. Never a file of another name
  (`M1_2727_1.accdb`, `M1 copy.accdb` stay); not when the `.mdb` could not be written (the `.accdb` stays, as the
  older database); one open in Access is left and named in the notes. Replace removes the replaced record's `.accdb`
  with its other files (`record_names` names both), the Google batch's wait the same.
- **Found and fixed on the way.** The text import (the first way) told the Text ISAM the import file was ANSI while
  CRATOR wrote it in UTF-8 (`CharacterSet=ANSI`): every non-English letter was garbled in the database, in the
  `.accdb` of before too (invented values: 3 of 3 garbled with f893cf7's writer). Now `CharacterSet=65001`. MBDL001
  has no such letters (0 non-ASCII cells of 1,90,890), so the owner's files of it were not affected.
- **Limits against the owner's data.** The same in Jet 4: 2 GB a database and 255 columns a table
  (`finish.access_problem` unchanged; the owner's template has 70), field names of at most 64 characters without
  `. ! [ ]` (`_access_field_name` unchanged); every field is Memo (Long Text), so the 255-character limit of a Jet Text
  field does not apply (MBDL001's longest value: 390 characters); Unicode stored as before. Size, MBDL001: the `.mdb`
  4,440,064 bytes, 23.3 a cell; the `.accdb` 4,526,080, 23.7 (the 22 bytes a cell of `ACCESS_BYTES_PER_CELL` still a
  fair estimate; 1 lakh x 70 columns is about 160 MB).
- **Row order.** An Access table has no order. Read with `SELECT *`, the rows follow the CSV's order for the first few
  hundred and then not, in the `.accdb` of before as in the `.mdb` (MBDL001: the first row out of the CSV's order is
  the 231st in the `.accdb`, the 202nd in the `.mdb`); matched by the scan's path (`FILENM`) every cell is equal. Not
  changed (no key or extra column added: the ERP's table stays as it was).
- **macOS.** The Jackcess helper is set to `V2000` (Jet 4) and `.mdb` names; it was not built or run (no Java on this
  PC), and SilverZone ships for Windows.

**Validation (23 November 2026).** `tests/test_access_mdb.py` (21): the names in both layouts and with the count,
`mdb` as a name of the kind, the listing of `.mdb` and the older `.accdb` (and what it never takes), an `.accdb` alone
takes the batch's name, an older batch's `.accdb` listed until an `.mdb` is there, a rewrite replacing it and nothing
of another name, beside the record for a batch from before 11 November, kept when the `.mdb` was not written, left and
said when open, Results listing and opening it (then the `.mdb`), Replace removing the replaced record's `.accdb` (another count or the same) and
leaving the owner's, the header check, a way that made an `.accdb` refused and the next tried, and on this PC each of
the three ways and the whole export for real (invented values with accented Latin and Devanagari letters and one of 300
characters, read back through ACE equal to the CSV; with `CharacterSet=ANSI` put back the text import and the export
fail it). The 14 touched or related test files pass in one process (424 passed, 1 skipped: a symlink test this
account cannot run), then the 21st `.mdb` test alone; the full suite is for the merge. End to end on
private agents (Offline only, AI blocked, a copy of the owner's template), MBDL001 as hard links: this code wrote
`Access/M1_2727.mdb` (Jet 4, engine type 5), CSV = Excel = `.mdb` cell for cell (2,727 x 70; the `.mdb` matched by
`FILENM`), the scans moved (2,726 Processed_files, 1 Error_files), Results listed and opened the `.mdb` (49 s run);
f893cf7's code wrote `M1_2727.accdb` (ACE, version byte 2); this code listed and opened that `.accdb`, and Save result
files wrote `M1_2727.mdb` (equal cell for cell again) and removed the `.accdb`, nothing else in the Access folder, no
note (5.4 s). Each way alone on MBDL001's CSV (2,727 x 70): all Jet 4 (engine type 5), every row equal to the CSV's;
the text import 1.3 s and 4.4 MB, the row inserts 356 s and 5.7 MB (the slow fallback, as before), ADOX 3.3 s and
5.5 MB.

## Note (23 November 2026): the copies beside offline handwriting run below normal priority

Decided with the processor split for 2.5.0's workload (ADR-059's addendum of the same day, for 2.5.1; the owner:
"utilising the whole PC", no change of quality). Beside a reading with offline handwriting on a computer of at most 16
logical processors the JPG copies are no longer held back from the bubble workers: `min(4, max(1, n // 4))` workers
(n = logical processors; 4 on 16,
`jpg_worker_reserve` still names them, so the Process screen's "N at a time" is right), each copy made at below-normal
thread priority while the bubble reading or the handwriting reader is still at work and at normal priority after
(`cpu_budget.jpg_below_normal`, `src/utils/power.yield_to_reading`, `agent/app.py` `reading_goes_on`). With 2.5.0's
split the copies ended half way through the reading and their four processors then stood idle; now they use only the
time the reading leaves. The scans' move still waits until every copy is made (`run_end.after_run(wait_for=...)`,
tested: `tests/test_copies_beside_reading.py`); the copies are byte for byte the same. Without offline handwriting
(Handwriting Off, AI only), above 16 processors (measured: no gain on 28) and alone (compress only) nothing changed.
