---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-15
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
   scans folder, a new path over 259 characters: left with the reason. A sheet whose record holds neither its size
   and time nor its bytes as read (`scan`, `sha256`: a file that could not be looked at when it was read) is never
   moved on its name: it stays for good, "with no record of what it was when it was read". Open in another program / no permission: tried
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
   Only a run named after its bundles is asked about the move (`app.py`, `start_run`: the switch is read only with a
   bundle layout's output root). Every run the SilverZone Process screen starts is one: the agent always reports
   `bundleLayout`, the screen then always starts a bundle run (and shows the switch only there), and a scans folder
   that is not a bundle and holds no bundle folders (the owner's `EBSR002`: `<letter>BDL<number>` is the only bundle
   name, `bundles.BUNDLE_NAME`) cannot be started at all: Start stays greyed out with "“EBSR002” is not a bundle
   folder, so the results cannot be named after its bundles ..." and the agent refuses it (400). A run asked for
   without `bundleLayout` (only through the API, as a test harness can) therefore moves nothing after it, even with
   the switch on; Results offers Move now for it like for any batch never moved (decision 9), and Move now moves its
   scans on the same proof (tested).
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
   moved whose scans folder is there, and not for one whose record proves no sheet's scan: its line says why and what
   to do, `scan_moves.OLD_RECORD`, and Move now is refused with it). `POST /session/{id}/run`: `moveScans`, `processedDir`, `errorDir`;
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

## Review 1 (14 November 2026): ten findings, and what changed

An independent review attacked the package and found no way to lose a scan's bytes or overwrite a file; it found ten
real problems. Each was reproduced, made a failing test and fixed:

- **F1, a batch showed and re-read another batch's scan.** Two batches moving to one chosen folder: a sheet of A that
  stayed (open in another program) and B's sheet then put at the place A's plan named. The resolver
  (`sheet_files.Locations.find`) now answers a place only for the sheet proven to be there: its move's progress says
  it was moved there, or the file has the sheet's own recorded fingerprint (for a copy, the copy's), or its very bytes
  (sha256, when the caller gives the record row). Otherwise its original place, the file there as it is (a scan
  changed in place is read as before), unless the sheet is known to have left it (this batch's move or another
  batch's moved it, or it was already gone): then only a file with its fingerprint there is it, never a scan of the
  same name put there since. Else the places other moves out of the same scans folder used (F7); else None, "The
  scan of this sheet is not available ...", never another file. Every opener uses it: the Results picture and Open
  sheet, checked sheets (`scan_file`), reading handwriting again, the unsure-AI pass, Google packing and merging, and
  the demo check (`_demo_image_matches` hashes the scan where it is now). A generated test (batches sharing and
  overlapping folders, sheets left behind at random, batches reading the same scans, scans removed or put back
  afterwards) checks that every reader gets its own bytes or nothing.
- **F2, Move now moved scans a run was reading.** Move now / Try again is asked for under the agent's locks
  (`app.move_guard`): refused while a run in any window reads that scans folder, JPG copies are made of it, or the
  batch is processed again (its record is swapped then). A Start checks the move under the same lock (`scans_held`),
  JPG copies too; a run that ended done holds its scans folder from the moment its session is let go until its move
  is asked for (`moves_pending`). Tested in both orders and in that window.
- **F3, 3.7 GB to plan 1,09,080 sheets.** The plan streams `sheets.jsonl`, taking only the fields it needs from the
  head of each line (`scan_moves.plan_rows`); the resolver keeps hashes and numbers and the cache holds 4 batches.
  Measured on WP-A's record of 1,09,080 sheets (401 MB): the plan 10.8 s with the process's peak working set at
  64 MB (49 MB before it; was 3,670 MB); the resolver +32 MB per batch held (was 48-54 MB, 16 kept), 2.2 s to load;
  the record's fingerprints for a caller giving only paths +21 MB, 4.1 s once. The move itself then holds its plan in
  memory: peak working set 228 MB at 1,09,080 sheets.
- **F4, an unexpected error left a move "waiting" for ever.** Every exit ends in a final state with the reason and
  Try again ("stopped" when planned, "failed" when not); the agent tries again to write it when the mover could not.
  "Busy" needs someone at the move (a job here, or another process holding its lock): a state that could not be
  written blocks nothing and shows as stopped, with Try again.
- **F5, a power cut dropped a move silently.** `state.json` and `file_moves.json` are written durably (flushed, then
  replaced). A plan without a readable state is a move not over ("stopped", Try again goes on); at start the agent
  also looks at the batches it knows for such a plan, should the list of moves have been lost. (Review 2: only a state
  lost on disk, with nobody at the move; one not read at an instant is not that.)
- **F6, one folder path of 248 characters stopped the whole move.** The plan checks folder lengths (247) as well as
  file lengths (259); those sheets (and other files) stay with "too long", the rest moves.
- **F7, an older batch lost its pictures when another batch moved the same scans.** Every move is written durably to
  this computer's list of moves (`<local data>/scan_moves.jsonl`: scans folder, batch, its two folders) before the
  first file moves; a batch whose scan is not at its place looks where those moves put it and below their folders, and
  takes a file only with the sheet's own fingerprint. Its reachability check samples its own sheets; Move now of such a
  batch says "The scans of this batch were moved with batch E2 (2) ...". Nothing is written into the scans folder.
- **F8, a read-only scan on another drive ended in two places.** As Explorer's move: the verified copy keeps the
  attribute, the original's attribute is cleared and it is removed; if it still cannot be, the copy made is removed
  (its attribute cleared first) and the scan stays with its reason, as it was.
- **F9, file names.** The record keeps only the count (`run.json resultCount`); the name is always this record
  folder's: a batch folder copied or renamed in Explorer writes its own files. Replace removes only the files the
  replaced record named (its own count, or the plain `E2.*` of a record without one); any other file of that pattern
  (the owner's `E2_1.csv`) is left and named: "E2_1.csv: not CRATOR's files for this batch, left in place." "The
  batch is there" still means its record folder or any file of its name pattern, so CRATOR asks before using it;
  without a record nothing is removed.
- **F10.** Names numbered when planned are counted with those numbered while moving; every other file moved and
  every renamed scan is listed in `moves/moved-files.txt`, opened from the line (**List**); the test that no result
  writer imports the resolver exists (source and a fresh process); a scans drive that disappears stops the move as
  "not available" instead of marking every scan "not found"; reasons that cannot pass (a link, too long, changed) get
  no Try again and no warning before every run of the folder.

## Review 2 (15 November 2026): readers of the move's record

WP-A's run of 10,000 sheets with Results in use (private agent, tip `9d60d16`): one status poll answered "stopped" (no
counts, not running) while the move went on and finished; the move took 28 s against 8 s on `dba319b`.

**Cause (proven, `tests/test_move_record_readers.py`, every test fails on `9d60d16`).** On Windows a file cannot be
opened at the instant it is replaced, nor while another program holds it unshared (PermissionError), and a file a
reader holds open cannot be replaced. `scan_moves.read_state` read `state.json` with `sheet_files.read_json`, which
turns any OSError into "no state", and F5's rule turned "no state beside a plan" into "the computer stopped"
(`stopped`, `recovered`). The same read decided more than the screen: `FileMoves.busy_scans` / `busy_batch` took that
"stopped" for "not moving", so a run, JPG copies or processing the batch again could start on a scans folder while its
scans moved (the worse defect); at start `resume` wrote "waiting" over a state it had not read. Every other reader was
checked for the same mistake and had it: `file_moves.json` read as empty (a run let in; the other moves dropped from
the list when one was added); the mover reading its own plan as empty and ending "done" with nothing moved; the
resolver keeping a failed read of `run.json`, the plan, the record or the list of moves as if it had read it (until the
file changed), and with `run.json` not read answering a file at a sheet's original place that another batch's move had
taken away (F1's rule bypassed); `moved_with` offering Move now on a misread; and the screens' look at the move's lock
taking it for an instant, so that a mover starting then answered "Another CRATOR is moving these scans" and waited
30 s. On the writer's side a reader holding `state.json` made every replace fail: `write_json` slept 50 ms, 100 ms ...
up to 9.5 s and then raised, which stopped the move (measured: two screens looking without a pause, 1,000 scans took
16.9 s and the move ended "stopped" at 747).

**Rules now.**

- A reader's open refused with PermissionError is tried again for about 0.2 s (`sheet_files.READ_WAITS`); what still
  cannot be read is "unread", never "missing" or "empty", and no cache keeps it.
- "Cut short" is concluded only from the disk and only with nobody at the move: `state.json` missing or damaged
  (looked at again after 5 and 20 ms), the plan read, and the move's lock free (`lock_state` False). A state not read
  is "moving" while a process holds the lock, else "unread" (neither over nor going on); both carry `unread`, and
  nobody writes over them (`request_move`, `retry`, `end_cut_short`, `resume` leave them as they are).
- "Busy" holds while someone is at a move whose state says waiting or moving or was not read (a job here or a process
  holding the lock): a run, JPG copies or the batch processed again are refused; a list of moves that cannot be read
  refuses too ("CRATOR cannot read its list of scans being moved just now ..."), and is never written from a failed
  read.
- The mover reads its own record patiently (about 5 s); a plan or progress it cannot read stops the move with the
  reason (Try again), never "done"; a state it cannot read ends the job without writing anything. Its counts while it
  moves never wait for a reader (`write_json(patient=False)`: two tries within 3 ms, else the next save, half a second
  later, carries them); the states the move depends on (moving, its end) are written as before, tried again quickly
  first. The lock is taken again for about 90 ms before another process is believed to be at the move.
  `moved-files.txt` is written whole (a temporary file, then a replace).
- The screens: a state not read with someone at it shows "moving" with the counts last read; with nobody at it, what
  was last read when that was final, else "The record of this move cannot be read just now (another program has it
  open); it is read again in a moment." (and the screen looks again). Move now is neither offered nor done on a misread
  ("The record of the moves of these scans cannot be read just now ...").

**Measured** (this computer, while another package's timings ran; the plain moves vary between 1.4 and 2.7 s for
1,000 scans):

| | `9d60d16` | now |
|---|---|---|
| `state.json` written as often as can be, a reader without a pause (3 s) | 10 saves, median 174 ms, slowest 1,872 ms; 22 reads refused | 92 saves, median 16 ms (the flush to disk), slowest 33 ms, 9 count saves left to the next; 0 reads refused |
| 1,000 scans moved as a job, two screens looking without a pause | 16.9 s, ended "stopped" at 747; "stopped" seen 54 times | 3.2 s, done; never seen |
| 1,000 scans, a screen look 8 times a second and a picture once a second | within the noise | within the noise (2.6 s against 2.2-2.6 s alone) |

**The trade-off kept: the move shares the agent's Python with every request.** At the rate the screens look (about
eight times a second in WP-A's run) the readers of the move's record cost the mover nothing measurable, before the fix
too, so they do not explain a move 3.5 times slower. What does slow it that much: the move is a thread of the agent;
CPU-bound Python work in its other threads (any request: the Results list, a summary, an edit) holds the interpreter
lock, and the mover, which gives it up at every file operation (four per scan), waits for it each time. Measured: a
thread busy half of the time made the move of 1,000 scans 4.4 times slower (1.0 s to 4.5 s, same code). On the tip
every summary request did per-sheet work and the Results page asked for it every 3 seconds (WP-A, by reading), where
on `dba319b` the agent was idle. Task master's ruling (15 November 2026): the move stays a thread of the agent for
now (its stop, its progress and the updater's wait stay as they are); WP-A removes that waste and measures the agent's CPU seconds and the move's time with Results in use on both tips. What
would change it: a move still more than about 1.5 times slower with Results in use than without; then the scans are
moved by a process of their own (`main.py --move`, as ADR-056's finish process), which no request can slow.

## Batches read by 2.3.3 and earlier (15 November 2026)

The owner's PC holds many batches read by 2.3.3 and older; Results offers them Move now. Every released version since
2.2.0 writes the same line for a sheet (`runner._record`, unchanged from 2.2.0 to 2.3.3, read in git; the mac builds
2.0.0 and 2.1.0 too): `i, file, rel, path, folder, sha256, scan, status, ...`, where `sha256` is the scan's bytes as
read ("" when the file could not be opened) and `scan` its size and time as read (left out when the file could not be
looked at). Records made before 7 October 2026 (never released) have neither. A launch-made record (WP-A's 2.3.3 run of the
owner's E2, 1,986 sheets: every line with both; `run.json` without `runId` or `resultCount`), copied with a hard-linked
copy of its scans and Move now's steps run on it: the plan gave every sheet its fingerprint and hash, all 1,986 moved
(1,967 to Processed_files, 19 to Error_files) in 1.0 to 1.6 s, each sheet's picture found with the bytes of its record, by
its record line and by its path, and reading handwriting again finds the scans. Nothing differs from a batch of this
version, so Move now and Try again work on such batches as on new ones.

What was wrong: a line without either (a sheet whose file could not be looked at when it was read, or a whole record
older than 2.2.0) was planned and moved on its file name alone: the same E2 with `scan` and `sha256` taken out of
every line moved all 1,986 scans, and a new scan of the same name put at such a sheet's place was moved as that sheet's.
Now such a sheet stays for good ("with no record of what it was when it was read"; no Try again), also in a plan made
before this rule; and a batch none of whose sheets has proof is not offered Move now: Results says "The scans of this
batch stay where they are: the CRATOR that read it kept no record of what each scan was ... To move them, process the
batch again with this version." and Move now is refused with the same words (`scan_moves.unprovable`, which stops at
the first line with proof). Its pictures are shown where the sheets were read, as before any move.
`tests/test_old_records_move.py`.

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

## Next steps

- **What a start costs per moved batch** (found by the 2.4.0 release check, 16 November 2026; measured, not changed).
  `FileMoves.resume` (`agent/file_moves.py`) is the agent's start-up handler, so it runs before `/health` answers.
  For every batch on Results whose scans were moved it reads the move's state and, the move being over, takes the batch
  off the list of moves by writing `file_moves.json` again, flushed to disk and replaced (`_settle`, `_drop`,
  `_set_index`), also when the batch is not on the list. On this PC (local disk): 1,000 known batches without a move
  0.04 s; 300 batches whose scans were moved 1.5 s, about 5 ms each, at every start. An update's helper takes the new
  version back out when its `/health` is not healthy within 40 s (`agent/updater.py` `_healthy`): at that rate about
  8,000 moved batches alone would fill the window, and a batch folder on a network path that does not answer can hold
  one look for the network's own timeout. Next: write the list only when the batch is on it, and look at the moves in
  a thread once the agent answers.

## For the main CRATOR

- **Port**: reading handwriting again reads the batch's own sheets from its record, not the folder (generic bug; port
  `run_handwriting_extraction`'s sheet list for `record_path`, without `sheet_files`); one browser window per scans
  folder (`scans_in_use` in `start_run` and `compress/start`); the Google-batch merge should say why answers were left
  out instead of counting them as "skipped".
- **Do not port**: the moves to Processed_files / Error_files and the count in the result file names (too much machinery
  for the generic product; bundle naming and `result_files.py` are SilverZone-only, ADR-054).
- **Know, for any long file job run as a thread of the agent** (a move, a copy, a hash of every scan): it shares the
  agent's Python with every request, and CPU-bound request work slows it several times over (a move of 1,000 scans
  4.4 times slower beside a thread busy half the time). Keep request handlers light, or give such a job a process of
  its own as the finish process has.
- **Port the reading rule** wherever a state file that is replaced whole is read while it is written (Windows refuses
  the open at that instant): a refused open is tried again briefly, and what still cannot be read is never taken for
  "missing" or "empty", nor cached.
