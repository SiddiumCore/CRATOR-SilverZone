---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-11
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
   `Access/<batch>.accdb` (and its `_ACCESS_EXPORT_WARNING.txt`), each folder made when its type is first written; the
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
   keeps its JPG workers (`jpg_worker_reserve`, 4 on most computers) and the bubble workers are reduced by as many;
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
