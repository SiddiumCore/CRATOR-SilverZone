---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-14
tags: [crator, decision/adr, silverzone, process, output, bundles, files, handwriting, ai-batch]
---

# ADR-057: Scans moved to Processed_files and Error_files after a run; the batch's sheet count in the result file names

- Status: built and tested in source on 14 November 2026 (work package B of the owner's list of that day).
  **SilverZone only** for the moves and the count (see "For the main CRATOR" for the generic bugs found on the way).
- Builds on ADR-054 (batches named after their bundles, `result_files.py`), ADR-026 (the run record), ADR-051 (Google
  batches) and the handwriting reading from Results.

## Context

The owner, 14 November 2026:

1. "After the file name ends I need a suffix of total sheets like this( _Totalsheets) like E2_1928. This will help keep
   me track."
2. "After the files are scanned in the input folder, a Processed_files folder in the input folder and shift all the
   input files and folders into that, like cut it. or Give an option to the user so that put the Processed_files folder
   anywhere they want, in the input folder is the default. Remember where they kept it. If the Processed_files folder is
   in the input folder then ignore everything in it when processing the program."
3. "Any file the CRATOR cannot process, by process I mean the MCQs, if the marker is missing, or the sheet is not
   straight, basically error files, If there are markers but not barcodes, then no problem because atleast the MCQ where
   processed. they should be in a different folder, and that folder will be in the Error_files. SAme the user can decide
   where to put it, if not the default is input. The error files will be in the respective folder they where in."

Asked through the task master, he chose: the count on the **result files only** (CSV, Excel, Access); the batch keeps its
name inside CRATOR, and a re-scan with another count is still the same batch. The **File Path and Folder columns keep the
original place** (where the sheet was scanned). Rulings of the task master: Error_files = `unreadable`, `no_markers`,
`frame_check`; the count includes error sheets; a stopped or failed run moves nothing; an error sheet fixed later stays
in Error_files; a kept copy is `E2 (2)_12`; Save readings files get the count, Export selected keeps its own; a scans
folder inside Processed_files / Error_files is read and nothing moves; the switch is on by default with Try again / Move
now; a folder whose sheets all moved is cut whole (its other files go to Processed_files).

He runs 1 lakh (1,00,000) sheets per run, 15 lakh in all; these scans are often his only copies.

## Decisions

1. **The count in the names** (`result_files.py`). The runner writes `run.json resultName = "<batch>_<total>"` for a
   shared batch (every sheet of the record, errors included); `result_path` uses it, so every writer and reader of the
   result files follows (the run, Save result files, Column order, Intelligence, handwriting and Google rewrites, the
   Results files list, Open Excel/CSV/Access, which now asks `result_files` instead of building `<folder>.<ext>`). A
   batch without `resultName` (older, or not shared) keeps its names. `batch_files(root, name)` finds the batch's files
   whatever their count (`E2.csv`, `E2_1900.csv`, the Access warning; never `E2 (2)_12` or `E2_M3_500`: bundle groups
   start with a letter); `batch_taken` and `free_batch_name` use it, so the same-batch question still finds a batch whose
   count changed. **Replace** with another count removes the replaced batch's files only after the finish process
   (ADR-056) wrote the new ones and exited 0 (one open in another program is named instead); a stopped Replace, or a
   finish that failed or was refused (another writer, exit 42), removes nothing. The removal holds ADR-056's lock of
   the batch's result files (`finish.files_lock`, `<batch>/.crator.lock`): another writer that holds them is waited for
   30 s, then the old files are left and the finished panel names them. The Google-batch wait removes them by
   any count too, under the same lock. Save readings (files of their own names), Open Excel and the move (no result
   file) neither take the lock nor wait for it; the lock file is never a scan, moved or a reason to keep a folder. Save readings:
   `E2_1928 - Intelligent - <time>`; Export selected: `E2 - 50 selected - <time>`. The Process screen names the files
   from the batch's name and ADR-056's count of its sheets (`GET /api/batches/count`): `name_with_total`.
2. **Identity stays, location is looked up.** `sheets.jsonl` is never rewritten: `path`, `rel`, `file`, `folder` stay
   where the sheet was scanned. They are the key of the handwriting rows, checkpoints, edits and Google manifests, and
   what File Path / Folder show. A separate record, `<batch>/.crator/moves/`, says where each scan went, and
   `src/generic/sheet_files.py` answers "where is this scan now" (`Locations.path`: the new place, then the old, then the
   new again, safe while a move runs) and "is it the scan that was read" (`fingerprint`: a copy on another drive with
   coarser file times answers the fingerprint the scan was read with). Every code path that opens a scan of a processed
   batch uses it: the Results picture and Open sheet, reading handwriting again, the unsure-AI pass, Google-batch packing
   and merging, grading's checked sheets. **Nothing that writes result files imports it**, so the new place cannot reach
   the File Path column (tested after every later action).
3. **What moves where** (`src/generic/scan_moves.py`), once, after a run that ended **done**, from the engine status in
   `sheets.jsonl`: `status == "error"` (`unreadable`, `no_markers`, `frame_check`) to Error_files, every other sheet
   (also no barcode, review, duplicate) to Processed_files, each at the same place below the folder (with the bundle's
   name first when the scans folder is a bundle itself, as Compressed Files). Defaults: `<scans>/Processed_files`,
   `<scans>/Error_files`; chosen folders must be directly in the scans folder or outside it, two different folders, not
   one of CRATOR's own (`location_problem`, checked before the run starts). A hidden `.crator-folder` marker is written
   into each before anything goes there.
4. **Folders cut whole.** When every sheet of a folder moved, its other files go to Processed_files (same place, same
   rules) and the emptied folders are removed, deepest first, with `os.rmdir` only (never a file); the scans folder
   itself stays, and so does a folder there that held nothing (made for the next bundle). A folder keeps everything when
   it holds a scan that did not move, a scan CRATOR does not read (PDF, GIF, HEIC, an archive: moving it would hide work
   never done), a link, a file new since the run started (except Windows' own `Thumbs.db` / `desktop.ini`), or moved
   scans of an earlier run. These other files are planned whole (`extra-<n>.jsonl`) before the first one moves; on
   another drive each is hashed before the copy, while copying and again after.
5. **Never lost, never overwritten.** The plan (every sheet's new place) is written whole and flushed to disk before
   the first file moves; progress is appended (`progress.jsonl`, flushed every 1,000 files or 0.5 s; a renamed place is
   flushed before the rename that uses it). Recovery decides from the disk. A file is removed from its old place
   only after the bytes at its new place were compared with it **in that same pass**: the run's sha256 for a sheet,
   the file's own hash for another file (and the old file must still be unchanged since it was read). Size and time,
   or a progress line saying "copied", are never proof for a removal: a file of the same name, size and time at the
   new place (a bundle restored from a backup, an Explorer copy, a drive with 2-second times) is somebody else's file
   when its bytes differ, is left alone, and the scan gets `name (2)`. Those shortcuts only answer when the old file is
   already gone (nothing is removed then). When both places hold a file, the old one is hashed too: it goes only when
   it still holds the bytes that were read and the new place holds them as well (a duplicate); an old file whose bytes
   are not those that were read (rescanned or edited since, even with the same size and time) stays, "changed since it
   was read", as any changed scan stays, and the file at the new place is left as it is. A scan that changes between
   its checked copy and its removal stays the same way, and that copy goes, as if nothing was moved. Nothing is ever
   replaced (Windows' rename refuses). A temporary copy is
   removed only when this move made it (created exclusively, its path written down at once); when the old file cannot
   be removed, only the copy made and checked in that very call is removed again. Same drive: a rename (atomic, keeps the file time). Another drive: copy to `<name>.crator-part`, hash
   while copying against the run's sha256, flush, hash the copy again, rename, then remove the scan; if the scan cannot
   be removed, the copy goes so that each file is in one place. A file changed since it was read, a link leaving the
   scans folder, a new path over 259 characters: left with the reason. Open in another program / no permission: tried
   again after 2 s and 10 s, then left with the reason. Space for every copy is checked before the first; a full disk, a
   drive that disappears (20 device errors in a row) or a folder that cannot be changed at all stop the move with a
   message (what moved stays moved). One process at a time moves a batch: an operating-system lock on
   `moves/lock`, released when its holder dies, so an agent restarted while the old one still closes waits for it.
6. **When.** The run's last act, ADR-056's `run_end.after_run` (after the finish process exited and the batch was
   registered), calls `FileMoves.after_run(batch_dir, run_id, scans_dir, choice, outcome, wait_for)`, set with
   `run_end.set_after_run` (`agent/file_moves.py`): the switch on (the run's `move_choice`), outcome "done" (the finish
   exited 0: a run stopped while preparing, reading or finishing, or failed, moves nothing; when the files were not
   written the finished panel says the scans stayed and that Move now on Results moves them), and the record must be
   this run's (`run.json runId`). The choice carries when Start was pressed: "a file new since the run started" counts
   from then, before ADR-056 lists the sheets (the record's `created` is the reader's start, after the listing). It
   writes `state.json` (waiting) and the batch into `file_moves.json` (local data folder), then runs the
   move as a job (`jobs`, kind `move`: the updater waits for it, a stop of CRATOR stops it between two files) once the
   run's JPG copies are done; it does not wait for the AI step after the run (packing and the unsure pass read through
   `sheet_files`). Moves not finished go on when the agent starts. Results opens at once.
   One truth for "is this move over": the batch's own `moves/state.json`. Every answer reads it (a run or JPG copies
   refused, the plan's busy and left lines, "running" on the screens, what goes on at start); `file_moves.json` only
   says which batches to look at: a batch is put on it before its state says "waiting" and taken off after its state
   is final, so it holds every move not over and, for a moment, perhaps one that is (never read as busy; an agent
   starting then drops it, or keeps it while scans were left behind, and starts no move). Try again waits for a job
   whose move is over to end (one job per batch).
7. **One window per scans folder.** A run or JPG copies on a scans folder another session reads or copies, or whose
   last batch's scans are still being moved out of it, is refused (409, the reason, with how far the move is), as are
   folders that cannot hold the moved scans (400): all known without listing a sheet, so refused before Start answers
   (ADR-056 lists the sheets after it), with the folder in use checked again when the run is registered (two windows
   pressing Start at the same moment). The Process screen asks the plan first and keeps Start disabled with the reason.
   Scans of an earlier batch that could not be moved are named before a new run ("a run now reads them again").
8. **Listing.** ADR-056's one listing of a scans folder (the run's, the quick plan, the count, the JPG walk, Test
   samples) takes `run_hooks.skip_dir_for`, which answers `sheet_files.skip_rule()`: folders named `Processed_files` /
   `Error_files` (any case, any depth) and folders holding the marker are left out, with one look for the marker per
   folder and none per file. The run lists the scans folder resolved, the JPG walk, the plan and Test samples as the
   screen gave it: the rule answers the same for both (chosen places are compared as resolved, case-folded paths
   worked out once when the rule is built), and the checks of the chosen folders, a move in progress and the count
   compare the resolved folder too (a junction, a subst drive, another case). A move from a scans folder drops
   ADR-056's count of it when it starts and when it ends, and the Process screen asks again once the move ended (its
   count, the result files' name, Start). A scans folder chosen inside one of them is read and nothing of it moves (`off`, with the line "This folder is inside “Processed_files”: its scans are read, and stay where
   they are.").
9. **Screens.** Process, Sheets panel: **Scans after reading** with the switch **Move the scans out when the batch is
   done** (on by default), **Processed_files folder** and **Error_files folder** (empty: inside the scans folder;
   remembered with the other Process choices), the problems, and a Ready line; the batch line names the result files
   once the sheets are counted (`result files E2_1928`). The finished panel and Results show the move (progress,
   counts, the folders' Open buttons, what stayed and why, **Try again**; Results offers **Move now** for a batch never
   moved whose scans folder is there). `POST /session/{id}/run`: `moveScans`, `processedDir`, `errorDir`;
   `GET /api/runs/moves`, `POST /api/runs/moves/retry`, `POST /api/runs/moves/open`.

Bugs found and fixed on the way (both fail on launch at `97f0290`):

- Reading handwriting again from Results listed the scans folder as it is now (`discover_sheets(input_dir)`) instead of
  the batch's own sheets: a scan added after the run was read (and paid for) as part of the old batch, and a sheet no
  longer in the folder lost its handwriting row. It now takes its sheets from `sheets.jsonl`.
- A Google batch threw away the answers of every sheet whose scan was no longer at its packed place ("skipped"): the
  merge compared the old place's fingerprint. It now asks `sheet_files`.
- Two browser tabs could read one scans folder at once (a run was reserved per session only).

## Consequences

- After a run the scans folder holds only what is not done; the result files still say where each sheet was scanned.
- A sheet's picture is wherever `sheet_files` says; code that opens a scan of a processed batch must ask it (a test
  lists the openers). Old batches (no move record) are read as before.
- The `inputDir` checks before reading handwriting or sending a Google batch became "the scans folder is there, or the
  batch's scans are found where they were moved" (a sample of the move's plan; the record is not loaded, so the check
  stays cheap for 1 lakh sheets).
- A move to another drive takes time and disk space (checked first); on the same drive it is a rename.

## Validation (14 November 2026)

Again after wp-b was rebased onto ADR-056 (wp-a) and ADR-058 (wp-c, `b19706b`), on that tip: the move and reader tests
(205), 3,000 seeds of the fault test (17.7 min, all passed), the full suite (12,064 passed; the 8 updater-redirect
tests that fail on launch too), the web tests and `tsc`, the 24 headless checks, the owner's four batches (CSV bytes,
Excel cells and Access rows identical between launch, the switch off and the switch on; move 3.2 s, 0 wrong) and the
1,00,000-scan kill (killed with 20,032 moved, 31 of them not yet in the progress file; finished by another process in
33.7 s; 0 wrong; the plan loads in 0.94 s). New since the first validation: a run stopped while preparing or while its
files are written plans no move and moves nothing; Save order as the files job with a column left out keeps File Path
and Folder; a file put in while the sheets are listed keeps its folder; with a file at both places the old one is
hashed too.

First validation, before the rebase:

- `tests/test_scan_moves.py`: the plan and places, collisions (also one appearing after the plan), changed, missing,
  linked and too-long scans, folders cut whole and what keeps a folder, the resolver during and after a move, a crash
  at every step of a copy, a real sharing violation, a full disk, a missing drive, a folder that cannot be changed, a
  stop and resume, a record processed again, two real processes (the first killed while it moves), and a randomised
  fault test: every file in exactly one place with its bytes after crashes and refusals at random points, on the same
  drive and through the copy path. 120 seeds in the suite; 3,000 seeds run once (14.1 min): all passed.
- `tests/test_moved_scans_readers.py`: every reader after a move (handwriting again, the unsure pass, Google packing
  before and after the move and merging, grading's checked sheets, the Results picture), a spy proving no picture is
  opened at its old place, the two bugs (they fail on launch: 3 sheets read for a batch of 2; 0 of 2 Google answers
  kept), the agent end to end (File Path and Folder unchanged in CSV and Excel after Save result files, Column order and
  Export selected), the switch off, chosen folders, refusals, a stopped run, the resume at start, Try again / Move now,
  Replace with another count, Keep both, Open Excel, Save readings.
- The owner's four batches (8,427 sheets as hard links, his template, handwriting off, 8 workers): launch, wp-b with the
  switch off and with it on wrote byte-identical CSV files (4,079,142 bytes; names `E2_E4_M1_S2.csv` against
  `E2_E4_M1_S2_8427.csv`), identical Excel cells; the move took 3.2 s (8,401 to Processed_files, 26 to Error_files, 0
  wrong, File Path unchanged).
- Another drive (C: to D:, both NVMe; 1,986 scans, 573 MB): 33.6 s, every copy's bytes equal to the run's sha256,
  nothing left on C:, no temporary file. Measured while the full suite ran beside it.
- 1,00,000 hard-linked scans: the plan on disk 5.5 s after the process started; the mover killed with 20,411 moved
  (17 of them not yet in the progress file), another process finished the rest in 38.6 s; 0 wrong; the plan of
  1,00,000 loads in 0.97 s, a lookup costs about 0.1 ms.
- Headless browser on a private agent (AI blocked): 24 checks (the switch and its words, the folders, refusals, a run
  moving its scans, Results, Keep both and the copy's files with their own count, Move now, a folder inside
  Processed_files).

## For the main CRATOR

- **Port**: reading handwriting again reads the batch's own sheets from its record, not the folder (generic bug; port
  `run_handwriting_extraction`'s sheet list for `record_path`, without `sheet_files`); one browser window per scans
  folder (`scans_in_use` in `start_run` and `compress/start`); the Google-batch merge should say why answers were left
  out instead of counting them as "skipped".
- **Do not port**: the moves to Processed_files / Error_files and the count in the result file names (too much machinery
  for the generic product; bundle naming and `result_files.py` are SilverZone-only, ADR-054).
