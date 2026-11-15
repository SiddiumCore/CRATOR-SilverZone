---
type: decision
status: accepted
platforms: [windows, shared]
last_verified: 2026-11-16
tags: [crator, decision/adr, large-runs, process, results, export, performance]
---

# ADR-056: Large runs: the run starts at once, the result files are written in steps by their own process

- Status: stage 1 built and tested in source on 14 November 2026 (owner's list of that day, items 1 and 7); stage 2
  built and tested the same day (Decisions, stage 2). Stage 2
  (a derived per-batch index: Results summary and pages from it, an edit changing one row) is decided but not built.
- Builds on ADR-012 (processes x threads), ADR-054 (bundle batches, shared folders) and ADR-033 (the run record).

## Context

The owner, 14 November 2026, after a run of 1,07,000 sheets on an office PC with the installed 2.3.3:

- Item 1: "When loading like 1 lakhs sheets, and pressing start processing, it takes a lot of time, like a lot. and it
  gets confusing regarding the program is working or not. While doing this in the CMD in the original version, it used
  to start immediately."
- Item 7: "We cancelled the handwriting model then let the omrs process, then when it was processed, the results tab
  didn't open. No matter how long we were there, it didn't open, neither did the output excel formed. Large data should
  not do this to CRATOR. This is a professional Program and it should feel like one."

Measured on this PC (i7-14700K, 28 threads, 64 GB, NVMe) with 1,09,080 hard links of MBDL001's sheets in 40 bundle
folders, 8 bubble workers, JPG copies, handwriting Offline started then stopped, as he did:

- **Start.** `runner.discover_sheets` resolved the full path of every file (`Path.resolve()`, 160-200 us a sheet, 87 %
  of the listing) only to compare it with the template's excluded files, and a start listed the tree 6-7 times
  (the plan when the folder was chosen, the plan again on Start, `plan_batch` and `count_omr_input_files` inside
  `POST /run`, the bubble reader, the handwriting reader, the JPG copies). Choosing the folder: 22-46 s with Start
  greyed out ("Checking the bundle folders..."); Start: a 69-84 s spinner with no Stop; then 21-34 s of "0 of 1,09,080
  sheets" with no message; **the first sheet 103-106 s after the click**. The original v1.1.2 read one folder at a time
  and printed a line per sheet: it never counted the whole tree first.
- **Finish.** The agent wrote the result files in its own process with every sheet in memory (`build_outputs` over
  `load_run`): 76 s, the agent at 3.42 GB; the bubble reader held every record until the end (2.54 GB). Results then
  needed 50 s of grey skeleton (`load_run` again; the record parsed before was still cached: 5.75 GB peak). A stopped
  handwriting reading made it worse: every sheet without a handwriting row cost `realpath` calls (55 s against 8 s).
  The batch was registered (in Results) only after the files were written, so a finish that did not end left no Excel
  and no batch in Results: what he describes. That "never" was not reproduced here; his PC's RAM, disk and CPU are not
  known (his logs arrive later), and this PC finished in 76 s.

## Decisions (stage 1)

1. **One listing, no file opened** (`src/generic/sheet_list.py`). `list_sheets` gives the same sheets in the same order
   as before (the oracle is launch's listing, kept in `tests/test_sheet_list.py`); a file is resolved only when its name
   is the name of one of the template's excluded files. An optional `skip_dir(path) -> bool` leaves a folder out of every
   listing of a scans folder (the full listing, the quick look, the JPG walk, Test samples); `run_hooks.skip_dir_for`
   gives it (None: nothing skipped). `runner.discover_sheets` returns it.
2. **Start answers at once** (`agent/app.py start_run`). The request checks only what is quick: the template, the
   folders, the batch named from its bundle folders (`bundles.plan_batch_quick`: the folders in the scans folder that
   hold a sheet, each looked at until its first sheet, and the sheets lying in it; the same name and the same refusals
   as `plan_batch`), an empty folder (refused at its first sheet). It answers with `preparing: true` and a `runId`. The
   run's thread then lists the sheets once, saying `Finding sheets: 34,000 found`, under the scans folder as the readers
   resolve it (`Path(-i).resolve()`: a mapped or subst drive, an 8.3 name, a junction above the scans or another case
   give the real folder, so every record holds the path and `rel` launch stored), checks the batch with every sheet
   (the name must still be the one chosen), makes the output folder ready, writes `sheets.txt` in the session folder and
   starts both readers with `--sheetList` and the JPG copies. **Stop works from the first moment**; a run stopped
   before its record is in place leaves no batch folder it made, no staging record, and its JPG copies are never
   begun. With a demo licence the sheets are still listed in the request (the ticket needs the count).
3. **The sheets are counted apart from the name** (`GET /api/batches/count`, `agent/sheet_counts.py`): Start is enabled
   as soon as the batch is named; the Process screen shows "counting sheets: 34,000..." then the number.
4. **The record is written as it is read** (`src/generic/record_sink.py`): each record goes to
   `.crator.new/sheets.partial.jsonl` when it comes back; at the end `sheets.jsonl` is copied from it in sheet order,
   byte for byte what launch wrote. A stopped run commits nothing and leaves nothing (the task master's ruling; review
   F11): its staging folder goes with the partial file in it, and a batch folder the run made goes too. Stop pressed
   while the finished reading waits to be put in place ("Waiting: every sheet is read; the result files of this batch
   are being written by Save result files...", stage `waiting_record`) would throw away a reading of every sheet: the
   Process screen asks once before it stops. `run.json` gains `runId`.
5. **The finish is its own process, in named steps** (`src/generic/finish.py`, `main.py --finish`, the same program as
   the bubble reader, so `CRATORRunner.exe` starts it). Steps: `handwriting` (what the run's handwriting reader read,
   also when it was stopped part-way), `check` (a first pass: the checks across sheets and the counts), `files` (the CSV
   and the Excel workbook in one pass, sheet by sheet), `access`. It loads the licence locally as the readers do (a
   protected template's key, the demo's mark on the files) but counts no scan. Each step is announced (`CRATOR_FINISH step=... index=...
   steps=... done=... total=...` and a `CRATOR_STAGE` line in words) and recorded in `.crator/finish.json`.
   `export.build_outputs` now calls `finish.write_result_files`: every caller (Save result files, the Intelligence
   switch, handwriting read from Results, AI batches) writes the same files without holding the batch in memory.
6. **One overlay function** (`src/generic/overlay.py`): `overlay_sheet(row, layers)` is one sheet's current values,
   issues and flags (the reading shown, handwriting, form checks, corrections, verified); `BatchChecks` the checks across
   sheets (a value read on two sheets, "Same on every sheet") learned in a first pass and applied in the second;
   `iter_sheets` both passes. Equal to `load_run`'s sheets key for key (`load_run` stays as the oracle in
   `tests/test_overlay.py`). Stage 2's index is to be built with the same function.
7. **The batch is in Results as soon as its sheets are read.** The watcher registers it before the finish. A finish that
   fails, is killed or is stopped leaves the run `done` with `finishError` (`{step, error}`) and the warning "The result
   files were not written (...): <reason> The sheets are read and saved: open the batch in Results and click Save result
   files to write them." `GET /api/runs/summary` gives `finish` (`done`, `running`, `failed`, `interrupted` when its
   process is gone, with the step), and Results says it above the list.
8. **Rewriting the result files is a job with progress** (`agent/finish_jobs.py`): `POST /api/runs/export`,
   `/api/runs/columns` and `/api/runs/intelligence` take `background: true` and answer with a job
   (`GET /api/jobs/{id}`: its step and how many sheets are written). Save result files uses it; its button says
   "Writing 54,000 / 1,09,080". Without `background` they answer as before.
8a. **One writer of a batch's result files at a time** (`finish.files_lock`). The run's finish, Save result files,
    Save order, the Intelligence switch, a second tab and a second CRATOR on the same batch all write through
    `write_result_files` / `run_finish`, which hold an operating-system lock on `<batch>/.crator.lock` (an empty hidden
    file beside `.crator`, not in it: the record folder is swapped whole when the batch is processed again). Another
    writer gets `FilesBusy` before it touches anything: HTTP 409 "The result files of this batch are being written; try
    again when that is done.", a files job's process exits 42 and its job says the same; `finish.json` stays the
    holder's. The run's own finish (`--waitForFiles 3600`) and the bubble reader's record swap
    (`runner._commit_run_dir`) wait for the holder instead, saying "Waiting: the result files of this batch are being
    written by Save result files ...". The system lets the lock go when its holder ends, also killed: `finish.json`
    "running" then reads "interrupted" (running only while the lock is held, not by process id). Each files job logs to
    its own `.crator/finish-<job>.log`, kept only when it failed.
9. **Excel and Access limits.** A worksheet that is full (1,048,576 rows) goes on in "Results (2)" with the same header,
   and Run info says which sheets are where (before: the rows past it were dropped silently). Access is refused with the
   reason, not tried, past 255 columns or an estimated 1.8 GB (22 bytes a cell measured: about 12 lakh sheets of 80
   columns).
10. **The status machine and its words.** "Preparing" (finding the sheets), "Processing", "Reading handwriting" (the
    bubbles read, handwriting still going: it said "Writing results / Output ready" for hours), "Finishing" with the
    step. The bubble reader says "Sheets read", not "Output ready", when the agent writes the files. "Stop handwriting
    only" stays stopped (the status turned it back to running when the bubbles were done).
11. **Cheap cliffs.** A status poll reads only what was added to the handwriting log (`agent/log_follow.py`; it read
    the whole log: 131 ms a poll at 1,09,080 lines). Successful status, health and job polls are not written to
    `CRATOR.log` (`agent/log_filters.py`; 3 MB held 2-3 hours of a run). The bubble reader stops handing over
    straightened sheets once the handwriting reader is stopped (`.reader-stopped`; 1,07,552 files were left); the
    reader's folder is renamed and deleted in the background after the run, and old session folders are deleted in a
    thread, not before the agent answers (15.4 s for one such folder). The JPG job's messages were already bounded (200
    lines).
12. **Caches.** A changed record is let go before it is read again (`runstore._base_layer`, `api.RunCache`); the caches
    hold at most about two big batches (250,000 sheets); one load of a batch at a time (a second request waits for the
    first). With every handwriting row matched by a sheet's exact path, a sheet without a row is not resolved
    (`runstore._Handwriting.bind`; the same matches).
13. **The end of a run** (`agent/run_end.py`): `after_run(batch_dir, run_id, scans_dir, choice, outcome, wait_for)` is
    the watcher's very last call, after the finish and the registration, whatever the outcome ("done" only when the
    finish exited 0); `wait_for()` is True once the run's JPG copies are done. What answers it is set with
    `set_after_run` (the scans move, ADR-057); without it nothing happens.

## Decisions (stage 2): Results at any size

14. **Each batch's list is an index on this computer** (`src/generic/results_index.py`): a SQLite file per batch in
    `<local data>/results-index/<hash>.<stamp>.sqlite` (`%LOCALAPPDATA%\CRATOR\results-index`), named by a hash of the
    batch's folder (no name or path in it). Not in the batch folder: SQLite's locking is not safe on network shares, a
    USB drive can go mid-write, two PCs may open one batch, a read-only share must still open, and a batch folder stays
    as its record left it. It is derived data and never the only copy of anything: built from `sheets.jsonl`,
    `handwriting.jsonl`, `edits.json`, `run.json` and the template copy, and built again whenever it is missing, damaged,
    of another schema, the record was processed again, the Intelligence switch or the template changed. About 3 GB of
    index files are kept, the least recently used going first; a forgotten batch's index goes at once; a batch
    processed again gets a new one right after its record is in place.
15. **What it holds.** Each sheet's place in its record (byte offset, length and a hash of its `sheets.jsonl` line and
    of its `handwriting.jsonl` row: every read checks the hash, and a line that is not the one expected (a batch processed
    again with Replace, a record restored from `.crator.prev`, a file rewritten between the check and the read) is never
    shown under another sheet's name: the request answers 409 and the index is folded in or built again); the sheet
    with its own layers (`overlay.overlay_sheet`) and after the checks across sheets (`overlay.BatchChecks`), the same
    functions the result files are written with; status, issue codes, values, a search string, unsure boxes,
    alignment; the duplicate groups and the "same on every sheet" tallies. A correction recomputes the sheet and the
    sheets of the duplicate groups it leaves and joins; a "same" column whose common value moved recomputes its column.
    `edits.json` or `handwriting.jsonl` written elsewhere (another tab or PC, a reading from Results, a Google batch part,
    the run's finish) is folded in for the sheets whose entry or row changed.
16. **The agent's indexes** (`agent/results_indexes.py`): kept current at each request (5 stats). A build or a big fold-in
    runs in the background into a new file that becomes the index only when complete; requests answer 409 with code
    `list_preparing` and the numbers meanwhile (never a success status: ADR-060, review 4), a correction waits for it.
    The AI starts that look into the list (Read unsure with AI, a Google batch, also right after a run) wait for a list
    being built while that goes on (ADR-060's `ACTION_WAIT_S`), off the agent's request loop; past it they say "The
    list of this batch is being prepared. Try again in a moment." and nothing is sent. A build started for a screen stops when the screen is left
    (it says so, or nobody asks for 45 s); nothing half-built remains. A disk that cannot hold an index (full,
    read-only) keeps it in memory while the agent runs and Results says so once; a build that failed is not tried
    again until the record changes. One lock per batch in the agent and SQLite transactions: a process that dies
    mid-update leaves the index as it was (rolled back) and the next request folds in what changed.
17. **The endpoints keep their shapes** and answer from the index: summary, sheets, sheet, image, edit, bulk, undo, files,
    export selected, template columns, open sheet; new: `sheets/ids` (the numbers of a list, or a part), `sheets/match`
    (which selected sheets are still in it), `sheets/position` ("n of m"), `sheets/names`, `index` (progress) and
    `index/cancel`. Every answer that shows sheets carries the counts and the list's `version`. Evaluate's checked-sheet
    and header previews read the index (`IndexSheets`), and a Google batch part's merge streams the sheets' state
    (`overlay.iter_sheets`): the agent holds no parsed batch.
18. **The screen fetches only the rows in view** (`ResultsPage`): a slot for every sheet, filled 200 rows at a time as
    they come near, 400 beyond each edge fetched ahead; rows, total and chip counts from one version, read again together
    after every action (a sheet put right leaves a filtered list as soon as its save lands; it stays open, "Not in this
    list"). A row not fetched is a placeholder that cannot be opened, ticked or edited; J/K wait for it; a page that
    failed says "Try again" in place. Ctrl+A and the header box select the list's sheet numbers at that moment; "Select
    all N matching" and the "Loading the list" lines are gone. Column widths from the whole batch. aria-rowcount is the
    list's total, rows carry aria-rowindex. "Preparing the list: n of m sheets" while the list is prepared.
19. **One writer of `run.json`** (C11): `runstore.summary_lock`, a lock byte of the batch's `.crator.lock`
    (`batch_lock.SUMMARY_AT`, beside the result files' `FILES_AT`), held across threads and processes by every writer
    (read, change, write): the name, the column order (both forms), the Intelligence switch, the handwriting record
    (after a run, a reading from Results, the unsure pass, a Google batch), a demo's counts, Results' device record
    (ADR-059). The runner writes its new `run.json` in the staging folder, swapped in under the files lock and then
    `run.json`'s lock (`run_folders.swap_record`, the runner's and a demo's swap; review R4-7: a name given during the
    swap put the old record's `run.json` over the new one). Windows refuses the swap's folder rename while any file
    inside `.crator` is open (even shared for deleting). WP-A timed the readers at 1,09,080 sheets (15 November 2026):
    the Results list's build holds `sheets.jsonl` open 11.8 s in one piece (the whole build 20 s, longer under a run's
    load), `load_run` 6.6 s. The swap therefore waits up to 180 s (`SWAP_WAIT_S`, was 30 s) while a file is held,
    and the Process screen says so ("a file of this batch's earlier results is open ... put in place as soon as it is
    closed"); past that the run ends with "the batch still shows its earlier reading: process it again". The lasting
    fix is the list's build and `load_run` reading the record in pieces and closing the file between them, so that
    no reader holds it for long; it is not built.
20. **The Intelligence switch** writes the files as the files job with progress (as Save order).
21. **A batch's folder belongs to one run** (review F9): `batch_lock.run_lock` (`RUN_AT`), taken by the agent's run
    before it writes anything in the folder (the `.crator.new` it clears, the files it drops) and held until its record
    is in place or thrown away and its finish has ended, let go before the run is said to have ended. Never waited for:
    a second run into the folder (another window that chose Replace, another PC on one output folder) is refused at
    Start ("This batch is being processed in another CRATOR window or on another computer...") or, when the two pressed
    Start at one moment, ends with those words before touching the folder. A stopped run that made the folder removes
    it with its lock file.
22. **The locks of a batch and their one order** (review R4-7; `src/generic/batch_lock.py` says the same): RUN, then
    FILES, then SUMMARY. A holder only asks for a lock later in the list: a run holds RUN while its reader puts the
    record in place under FILES then SUMMARY and its finish writes the files under FILES (SUMMARY a moment for the
    counts); Save result files and every files job take FILES then SUMMARY, never RUN; a `run.json` writer takes
    SUMMARY alone and asks for nothing while holding it. RUN is never waited for, so nobody waits on its holder. WP-B's
    moves lock (`scan_moves.MoveLock`, `<batch>/moves/lock`) is taken without waiting and nothing is asked for while it
    is held; a run is refused while its batch's scans are moved, and the move begins only after the run let RUN go.
    The agent's own locks (`processes_lock`, then `compress_jobs_lock`: Start, Move now / Try again and JPG copies
    check and register under them, ADR-057 review F2) are held for looks and registrations only: under them a batch
    lock is only looked at (`run_busy`: Move now is refused while a run of any CRATOR or computer holds the batch),
    never waited for; a holder of a batch lock may take them (the run's watcher, holding RUN, does), as their holders
    never wait for a batch lock. Nothing can wait in a circle. A look whether a lock is held (`held_elsewhere`, every summary) tries the holder's
    flag byte (the byte after the lock), never the lock itself, so a writer that does not wait is never refused by a
    look (review F13).
23. **A change is never reported as failed for its files** (review F1). The Intelligence switch, a column order, a
    handwriting reading (Read handwriting, the unsure pass) and a Google batch's answers are noted in the record before
    or as they are made (`finish.note_files_behind`, `.crator/files-behind.json`: what the files do not show yet); a
    write of the files that began after the note removes it (`write_result_files`: not when a file another program
    held kept its old contents). Their files are written by a job (or in the request) that waits for another writer
    ("Waiting: the result files of this batch are being written ... they are written again after that"), never 409;
    files that still cannot be written leave the change kept and say why (`filesNotWritten`). A correction saved while
    a writer holds the files is noted too. Results shows the note ("The result files do not yet show the Intelligence
    switch (now off). Click Save result files to write them.") and follows a running finish's steps. A note its file
    could not take (another program held `files-behind.json` past every wait; 15 November 2026) is kept in the agent's
    memory and shown all the same; each later look of Results tries once to write it into the file and lets it go from
    memory once it did. Limit: an agent closed within those seconds, before a look could write it, loses that note
    (the change itself is kept; only the reminder that the files do not show it goes).
24. **The run's handwriting is never lost silently** (review F2). The finish's first step copies the reader's
    `handwriting.jsonl` whole or not at all (`finish.copy_whole`; the checkpoint's rows when the reader stopped before
    WP-D's `write_in_order`). The record put in place says where its handwriting waits (`finish.json` "pending",
    `handwritingFrom`); a stage whose rows did not reach the record is moved out of the window's working folder
    (`<local data>/handwriting-kept/`) instead of deleted; every later finish or write of the files does that step
    first from it; a stage that is gone is said ("The handwriting read during the run of N sheets was not kept ...
    read it again"), never written as blank readings, until a reading from Results.
25. **The release check runs a batch** (review F7): `tools/nuitka/smoke_release.py` (Publish-CRATOR.ps1's check of
    the signed copy) processes a four-sheet bundle batch with offline handwriting through the agent's own command lines
    (sheet list, finish with the stage, the index on first open, a files job, a files job that waits for another
    writer) and fails the publish if any does not work; `--source` runs the same against the source agent.

## Consequences

- At 1 lakh sheets the first sheet is read seconds after the click with words on screen meanwhile, and Results answers
  within a second: at 1,09,080 sheets, cold (a new agent, the index on disk), its summary 0.78 s (50-51 s at launch),
  the first rows 0.20 s, a filter 0.14-0.47 s, a search 0.33 s, an edit 0.36 s (15.5-16 s), a bulk verify of 2,000
  sheets 1.21 s and its undo 1.18 s (16 s), the agent 170 MB with the batch open (3.3 GB); the list of a batch opened
  for the first time on this computer is prepared in about 19 s, with its progress.
- `POST /session/{id}/run` answers before the sheets are counted: `total` is 0 in its answer (the status has it);
  a folder whose bundles changed between Start and the listing ends the run with the reason instead of a 409, and a
  reader that cannot be started ends it as an error with the reason ("Failed to start process: ...") instead of a 500.
- A finish that fails writes no file of its `files` step (the CSV and Excel are written together, then put in place):
  before, the CSV could be new and the Excel old after an error. A file open in another program is still kept and named.
- The packaged build needs nothing new: `main.py --finish` is the runner's own command line, and every module under
  `agent` and `src.generic` is compiled and imported by the release smoke check (`PACKAGED_MODULES`).

## Verification

14 November 2026, in source, on the PC and the 1,09,080-sheet tree described above; a private agent, AI blocked.

| At 1,09,080 sheets (handwriting Offline stopped at about 1,500, JPG copies, 8 workers) | Before | After |
| --- | --- | --- |
| Folder chosen: batch named, Start enabled | 22-46 s | 0.4-0.6 s (the count follows in about 1 s) |
| Start clicked: the request answers | 69-84 s spinner | 0.1 s, "Preparing / Finding sheets" |
| First sheet read after the click | 103-106 s | 2.3-4.6 s (three starts; every sheet found 0.6-2.4 s after the click) |
| The finish | 76 s in the agent, agent at 3.42 GB | 99 s in its own process (83 MB), agent peak 269 MB |
| Bubble reader's memory at the end | 2.54 GB | 182 MB |
| Results summary, cold | 50-51 s | 13.4-13.8 s |

- Reading speed, controlled (HEAVY.lock held, nothing else heavy; launch = a clean export of 97f0290; each side's
  bubble reader started from the command line as its agent starts it; the owner's template, handwriting off, 8
  workers; sheets a minute between 20 % and 80 % of the sheets):

  | | launch | this change |
  | --- | --- | --- |
  | MBDL001, 2,727 sheets, alternating L/W x3 | 8,773 / 8,725 / 8,404 (spread 369) | 8,499 / 8,536 / 8,228 (spread 308): -2.5 %, within the spread |
  | 20,000 sheets of the big tree, L, W, W, L | 8,064 / 8,282 (spread 218) | 8,653 / 8,614 (spread 39): +5.6 % |
  | 20,000 sheets through the agents, JPG copies on | 7,450; copies done at 124 s; first sheet 12.7 s | 7,565; copies done at 110 s; first sheet 1.4 s |

  No slower reading: the 4,859 a minute of the 1-lakh run was taken with other work on the PC.
- The owner's four batches (MBDL001, EBDL002, EBDL004, EBSR002), launch (97f0290) against this change through the
  command line with his template: `sheets.jsonl` byte for byte, `run.json` key for key (but the times, speed, workers
  and `runId`), the CSV byte for byte, `counts.json` equal, every Excel workbook part byte for byte except Run info,
  whose cells differ only in the output folder and the processing speed; the Access database made from each CSV equal
  row for row (80 columns; 2,727, 1,986, 2,425 and 1,289 rows).
- A finish killed half-way through its `files` step: the batch is in Results, which says "interrupted at Writing the
  result files"; Save result files writes both files with progress. A file named "Excel" where the Excel folder
  goes: the run ends `done` with the reason in words, and the batch can be repaired the same way.
- Headless, the Process screen: the batch named at once, Start enabled while the sheets are counted, Preparing then
  Processing, Stop leaving nothing in the output folder, the finish shown step by step, then Finished.

Stage 2 (14 November 2026, under HEAVY.lock, the 1,09,080-sheet batch, a private agent):

- Cold (a new agent, the index on disk): summary 0.78 s, first 200 rows 0.20 s, Needs attention 0.20 s, Errors 0.14 s,
  Edited 0.47 s, a search 0.33 s, the last page 0.31 s, a sheet 8 ms, "n of m" 3 ms, the numbers of the whole list
  0.29 s, an edit 0.36 s, a bulk verify of 2,000 sheets 1.21 s and its undo 1.18 s; the agent 170 MB (peak 192 MB).
  The list of the batch opened for the first time: 19.7 s from the page's load to its first rows, with "Preparing the
  list: n of m sheets" moving.
- Headless, the screen at 1,09,080: aria-rowcount 1,09,081; far down, placeholders then rows; J held down (a key every
  33 ms, 400 keys) from rows not yet fetched: every sheet shown in turn, none skipped, key to sheet median 32 ms, p95
  38 ms, max 176 ms; Ctrl+A "1,09,080 selected"; V in Needs attention: chip, list and "n of m" agree after it.
- The owner's four batches (records made by launch, i.e. 2.3.3 batches: no runId, no finish.json) through one scripted
  Results session headless on launch and on this change, each on its own copy (6 sheets: search, open, Enter, an
  answer key, V; Errors, Ctrl+A, Mark verified; Save result files): edits.json and audit.jsonl equal (but the times),
  the CSV byte for byte and the Excel workbook cell for cell, on all four.
- Tests: the index against load_run on every sheet, count, filter, position and the handwriting progress, and after
  random sequences of corrections, verify, bulk actions, undo and foreign writes (edits.json and audit.jsonl equal to
  the old path's); handwriting written again; the Intelligence switch; reads by offset against a record replaced,
  restored with the same size and time, and rewritten; the agent's preparing, cancel, damaged index, full disk, forget,
  a writer dying mid-update and several writers at once; Evaluate's checked sheets and header preview byte for byte;
  a Google batch part merged both ways (moved scans before or after packing, a replaced scan).

## Addendum (16 November 2026): the handwriting reader's start at a lakh

- **Found** on the owner's run of 1,09,080 sheets (16 November 2026, 2.4.0 from source): the bubble reading started at
  once, the first handwriting sheet was read about 70 s after the click (from his log and the processes' start times:
  the handwriting worker 02:19:53, its card process 02:20:13.5, its reader processes 02:20:55.5). At 2 lakh sheets about
  130 s.
- **Cause.** `run_handwriting_extraction` worked out every sheet's key (`runstore.path_key`: the full path resolved,
  case and Unicode normalised; 0.17-0.19 ms a sheet in his run, the cost decision 1 took out of the listing) three times
  before it read the first sheet: the count of the sheets still to read, the loop over the sheets read before, the list
  of the sheets to read (about 19 s each at 1,09,080). Then five more times a sheet while reading it (the stage file,
  the card's check, the carried values, the row written, the row counted) and twice more in `write_in_order` at the end:
  ten a sheet in all. The same in 2.3.3 (`97f0290`): old, not a regression.
- **Why the runs of 14 and 15 November did not flag it.** They timed the first sheet read (the bubble reading's,
  decision 2) and the handwriting's speed and end (ADR-059). The fed runs of 15 November sampled the handwriting every
  5 s: its first sheet at 5-10 s (2,727 sheets), 35-40 s (40,905) and 50-55 s (59,994), taken for the reader waiting
  for the bubble reading's straightened sheets. No check set the reader's start against the number of sheets.
- **Change** (`src/generic/handwriting.py`, `SheetKeys`). Each sheet's key is worked out once in a reading and kept by
  the path as written (`str(path)`, which is also the `path` of the sheet's rows). The key is `path_key`'s, character
  for character (records, checkpoints, stage files and corrections are joined by it); only when it is worked out
  changes. A new reading (nothing read before, the usual case) works out no key before its first sheet: every sheet is
  to read, and each sheet's key is worked out in its own thread when it is read. A reading that continues one works out
  each path once before its first sheet, the rows of its checkpoint, `handwriting.jsonl` and run record included (a
  path written in another letter case is one more). Nothing is worked out again while reading or in `write_in_order`;
  `carried_values` works out a row's key only once some row carries a value. The kept keys take about 230 bytes a sheet
  with 151-character paths (about 0.05 GB at 2 lakh sheets). The continuing reading's pass on threads was measured
  (4 threads 1.6 times as fast, 8 no faster) and not built.
- **Verified.** Calls of `path_key` counted in readings with a stand-in reader (12 sheets; before / after): a new
  reading 36 / 0 before the first sheet and 120 / 12 in all; half read before (one row's path in capitals, AI-boxed
  values carried) 54 / 13 before the first sheet, 96 / 13 in all; all read before 48 / 12 before, 60 / 12 in all; a card
  caught wrong with its sheets read again 36 / 0 before, 142 / 12 in all. In each, `handwriting.jsonl`, the progress
  counts and the sheets read are the old code's (`tests/test_handwriting_keys.py` asserts the new numbers and the
  behaviour). Without any reading, on 20,000 empty files given as the sheet list (this PC, 0.105 ms a key): the call to
  the first sheet handed to the threads 6.31 s before, 0.086 s after (three runs each, within 0.01 s); all 20,000 read
  before 8.5 s and 2.36 s, then `write_in_order` 2.25 s and 0.085 s; a new reading's `write_in_order` 3.83 s and 0.11 s.
  Scaled (estimates): at 1,09,080 sheets 34 s to 0.5 s before the first sheet and 21 s to 0.6 s at the end; at
  2,18,000, 69 s to 0.9 s and 42 s to 1.2 s. With the 0.17-0.19 ms of his run, about 1.7 times those before figures.
- **Measured through the agent** (16 November 2026, exports of `2a57c04` and of the change, a private agent, the
  owner's template as it will be, JPG copies, Balanced, the card Automatic, AI blocked; seconds from the click, the
  processes' own start times):

  | 1,09,080 sheets (WP-A's tree, hard links) | Before | After |
  | --- | --- | --- |
  | Handwriting worker started | 1.0 | 0.7 |
  | Its card process started | 25.3-25.5 | 1.4 |
  | Its 7 reader processes started | 75.6-75.7 | 2.2-2.3 |
  | **First handwriting sheet read** | **81.1** | **6.8** |
  | First bubble sheet read (unchanged) | 3.2 | 2.7 |

  At 2 lakh sheets the after figure stays about the same (estimate: 0.5 s more of the sheet list). One batch (MBDL001,
  2,727 sheets) through the agent, before against after, the card used and kept by both: 2,737 of 2,740 output files
  byte for byte (`sheets.jsonl`, `handwriting.jsonl`, `counts.json`, the CSV, every JPG copy); the Excel workbook's
  Results 218,240 cells equal, Run info different only in Output folder, Started and Processing speed; `run.json` and
  `finish.json` different only in times, ids, paths and the card's own counts. A reading of that batch from Results
  (`--hwRecord`, the card) killed with its 14 processes at 1,003 rows and continued: it started at 1,022 of 2,727 read
  (the checkpoint whole) and ended 2,727 read, 1 failed, as the reading not stopped; `handwriting.jsonl` byte for byte
  that reading's and the run's own.

## For the main CRATOR

Port everything except the bundle plan and the after-run seam's use: the one listing (`sheet_list.py`, `skip_dir`
optional), the sheet list handed to the readers, Start answering at once with Preparing and Stop, the record written as
it is read, the finish process in steps with `finish.json`, the overlay function, the batch registered before its files,
Save result files as a job, the Excel continuation and the Access limits, the status words, the quiet log, the
growing-log reader, the background clean-ups and the cache rules. The main CRATOR has no `bundles.py` and no
`result_files.py`: its `start_run` keeps its own refusals (an empty folder, the dated folder) and `write_result_files`
writes beside the record as `build_outputs` does there. `agent/run_end.py` can be ported empty (nothing is set).
