---
type: decision
status: accepted
platforms: [windows, macos]
last_verified: 2026-11-15
tags: [crator, decision/adr, results, large-runs, performance, reliability]
---

# ADR-060: The Results index made safe under load, failure and change (review 4 of ADR-056 stage 2)

- Status: built and tested in source on 14 November 2026 by WP-E (branch `wp-e` from `wp-a` at `febaa40`), from the
  fifteen findings of the fourth independent review of ADR-056 stage 2. Thirteen are fixed here; finding 7 (the
  runner's record swap against the run.json lock) and `runstore._BASE_CACHE` (half of finding 8) stay with WP-A.
  The number of this ADR is for the task master to confirm.
- Builds on ADR-056 decisions 14-20 (the index, the screen fetching the rows in view, one writer of run.json).
- Confirmed by the task master on 14 November 2026, with the three defaults below.

## Context

The review compared every Results answer with the old path (`runstore.load_run`) over random sessions and found the
index right while things go well, and wrong around the edges: an action answered "preparing" (HTTP 202) was shown as
done ("Undone", "already verified"); a Shift-click range resolved against a newer list than the one on screen ticked
sheets the user never saw; a damaged index failed for ever; Ctrl+A then Mark verified at 1,09,080 sheets took 116 s and
3.5 GB (launch: 12 s); a full disk reported a saved correction as unsaved and then broke the batch; another PC's
correction written with the same size within a USB drive's 2-second clock was never seen; half-built files stayed for
ever; an issue filter with two codes listed sheets twice on SQLite 3.51 (the source environment) but not 3.53 (the
build); Evaluate folded non-ASCII names as SQLite does (ASCII only), crashed its master-sheet dialog on a 202 and lost
`raw` / `size` when a sheet was matched by id; a record that could not be read was blamed on this computer's disk.

## Decisions

1. **"Preparing" is never a success.** The agent answers a request that needs a list being prepared with 409 and its own
   code, `{"code": "list_preparing", "message", "detail", "preparing": progress}` (app.py), so no caller, known or not,
   can take it for done. The screen turns it into its progress (`resultsList.listError`). An older agent's 202 is still
   understood (`ready`).
2. **Who waits, who is refused.** A list read waits up to a second from the start of the work, then shows the progress
   (as before). **A correction, a bulk action or its Undo made while a reading or a bulk action is being folded into
   the list is not held up by it** (`Indexes.for_change`, WP-A's measurement of 3.9-7.1 s at 10,000 sheets): it is
   written to edits.json at once with the same entry and audit lines as the old path, its values read from its record
   line and its handwriting row in the new reading (the fold-in tells where the reading's rows are as soon as it has
   found them), and the list folds it in after the work. The index is in WAL mode, so these reads of the list as last
   committed are never blocked by the update. At 1,09,080 sheets a correction made as a full reading's update began
   waited 0.84 s for the rows to be found and was written in 33 ms, while the update took 48 s; it was folded in in
   0.38 s after. A build (first open, the Intelligence switch, a new template) is waited for while it goes on
   (`results_indexes.ACTION_WAIT_S`, 15 minutes: a build of 10 lakh sheets on a slow PC), and so is Export selected;
   past that the action is refused with the words above and nothing is changed (the Undo is kept). Copy file names does
   not wait (the clipboard needs the click's moment).
3. **A list resolved by its places names its version.** `sheets/ids` takes `version`; a list that is another one now
   answers 409 `list_changed` and nothing. The screen sends the version of the list it shows for a Shift-click range
   over rows not fetched and for Ctrl+A / the header box; on `list_changed` nothing is selected, the list is read again
   and the line under it says *The list changed while you were selecting. Select the sheets again.* Rows already on the
   screen are used as they are (they are what the user saw).
4. **Pages of two versions are never drawn together.** The screen reads the rows in view again (three times) until they
   come from one version; if the list keeps changing, what is on the screen stays and it is read again in a moment.
5. **A damaged index is built again, once.** Any SQLite error while the index is used is classified
   (`results_index.db_error_kind`): busy (said, nothing else), this computer's disk full / read-only / failing, or a
   damaged file. A damaged file is closed, deleted and built again with the usual progress; a second failure in a row,
   or a disk error, keeps the batch's list in memory while CRATOR runs and Results says so once (no loop), in the app's
   words (`results_indexes.disk_words`: "the folder that keeps it on this computer cannot be written", "this computer's
   disk is full", never SQLite's "unable to open database file"). **The memory copy is bounded**: a list in memory
   holds about 3.3 KB a sheet (364 MB measured for 1,09,080 sheets with handwriting on every sheet; a 10 lakh batch
   would be about 3.6 GB), so at most 512 MB of lists are kept in memory in all (`MEMORY_BUDGET`); another batch's list
   in memory is let go first (the least recently used; it is prepared again when it is opened), and a batch too big for
   the room is not kept at all: *Results cannot show this batch's list now: ... it is too big to keep in memory (about
   N MB). Make room on this computer's disk ...*. A finished build is put on the disk (`fsync`) before it is renamed
   into place, and the live index commits with `synchronous=FULL` in WAL mode (its `-wal` / `-shm` files go with it).
6. **A written change is reported saved.** edits.json (and audit.jsonl) are written first, the index after. Any failure
   after the write (the record changing under it, a full disk, a damaged file) is `results_index.Saved`: the answer is
   OK (a correction without its row, `sheet: null, listChanged: true`, and the screen reads the sheet and the list
   again; a bulk action with its Undo token), and the index is folded in or built again. A failed transaction is rolled
   back only if SQLite has not already (`_rollback`): never "cannot rollback" over the real error.
7. **handwriting.jsonl by its bytes where a clock could hide a rewrite.** handwriting.jsonl can be rewritten by another PC sharing the
   batch's folder (a reading from Results, the AI pass, a Google batch part merged there), and on a drive with a coarse
   clock (FAT32 keeps 2 s, exFAT 10 ms, some NAS) a rewrite of the same size keeps its time. The index keeps the
   digest of its bytes as read (`OffsetHandwriting.digest`) and compares it, on the batch's first look and at most
   every minute, only when the file's time is a whole number of 10 ms (`coarse_clock`: on NTFS, 100 ns, a rewrite
   always shows in the time, so nothing is read there); 115 ms for the 97 MB of a lakh of sheets. A difference is
   folded in like any new reading.
8. **edits.json by its bytes.** The index keeps a digest of edits.json's bytes beside its time and size, compares it
   when the screen opens a batch (the summary) and at most every minute while it is used (12 ms for 6.1 MB, 1,09,080
   entries), and adopts the file it wrote only when the bytes it read were the ones the index held
   (`editsHashBefore` from `runstore.read_edits_digest`); otherwise every sheet is compared with the file. A foreign
   file's time and size are never taken for the agent's own write.
9. **A correction needs no record line.** The index keeps each sheet's own layers before the corrections
   (`overlay.overlay_base`, the per-sheet part of `overlay_sheet` up to the corrections, in a table of its own), so a
   correction, verify, revert and their undo are `overlay.apply_edits` over it; `overlay_sheet` is now exactly those two
   in a row (the finish and every result file use it, unchanged in output). Values for a correction's audit line are read
   from the record only when the correction asks for one, a chunk of sheets with one opening of the record.
10. **A bulk action of many sheets is written at once and the list follows in the background.** More than 2,000
   changed sheets (`SYNC_LIMIT`): the answer comes after edits.json is written, and the list is updated by a background
   task with its progress (*Updating the list with the changes: n of m sheets*); other requests for the batch are not
   blocked meanwhile (they get the progress). The update goes a chunk of sheets at a time, in one transaction, in one
   pass when the template has no checks across sheets. The Undo record is kept packed (614 KB for 1,09,080 sheets).
11. **Leftovers go.** On the agent's first use of the folder: half-built files (on Windows those another agent holds
    open cannot go), journals of indexes that are gone, the indexes of batches that no longer exist (their drive is
    there, their record is not; a USB drive or network folder not connected keeps its index), then the size cap, which
    now counts every file of the folder. A new build and Forget remove every file of the batch.
12. **Each sheet once in an issue filter.** `i IN (SELECT i FROM issues WHERE code IN (...))`, a membership test, never
    an `EXISTS` that SQLite 3.51.0 turned into a join with a row per matching code.
13. **Evaluate as before.** The master sheet by its name folded as Python folds case; the master-sheet dialog says the
    list is being prepared and asks again; iterated sheets carry `raw` and `size` (what `checked_sheets.build_spec`
    reads) for a sheet matched by id.
14. **A record that cannot be read is said as that.** An OSError while the record is read (SQLite never raises one) is
    `RecordUnreadable`: *The record of this batch could not be read (...). Is its drive or network folder connected?*,
    tried again when the record changes; this computer's disk is never marked failed for it.
15. **The index's lock in the batch's lock order** (`batch_lock`, WP-A: RUN, then FILES, then SUMMARY). The index's
    lock of a batch comes after RUN (the run's watcher builds the list while it holds RUN), and no lock of that file is
    asked for while it is held: the note that the result files do not show a correction (SUMMARY) is taken after the
    index is let go.
16. **The build holds no handwriting rows.** Only their places; rows are read a chunk at a time (one short opening of
    the file per chunk, so a writer replacing it is never refused). Peak of a build at 1,09,080 sheets with a row on
    every sheet: 208 MB (the process).

## Defaults and why

- **An action waits up to 15 minutes for a list being built** (`ACTION_WAIT_S`): a build of a lakh of sheets takes 45 s on
  this PC (handwriting on every sheet) and about 3 times that on the office PC; 10 lakh sheets would take minutes. A
  correction or a bulk action should be done, not refused, when the user only has to wait; past 15 minutes something is
  wrong, and saying so is better than an open request. The same wait is used by the AI start checks (the unsure pass,
  the Google batch, also the Process screen's Google batch right after a run, while the list is still being built:
  with WP-A's 120 s it was refused on a slow PC at 1 lakh, and the result files were written without Google).
- **More than 2,000 changed sheets are folded into the list in the background** (`SYNC_LIMIT`): up to that the update
  takes a few tenths of a second in the request (about 15 s for 1,09,080 sheets, so about 0.3 s for 2,000), and the
  answer can carry the rows and counts at once; beyond it the answer must not wait.
- **At most 512 MB of lists are kept in memory** (`MEMORY_BUDGET`, a full or unwritable disk): one list of a lakh of
  sheets (364 MB measured, the owner's batches are about a lakh) fits with room; a second goes in place of the first,
  and a batch of 10 lakh (about 3.6 GB) is said, not kept, so a full disk never makes the agent several GB.

## Consequences

Measured on a copy of the 1,09,080-sheet record (handwriting rows on every sheet, invented values), one process, one
core, while the owner worked on this PC (noisy): build 45 s (index 294 MB, peak 208 MB); Ctrl+A + Mark verified written
and answered in 1.7 s, the list updated in the background in 15.3 s (peak 339 MB); its Undo 1.5 s + 15.6 s; one
correction 20 ms. Launch did the same Mark verified in 12 s in the request (9.2 s of it reading the whole batch, 3.8 GB);
the review measured 116 s and 3.5 GB before these fixes. The whole-machine timings at 1 lakh and 10 lakh wait for a
window (no heavy runs while the owner works).

## Verification

- `tests/test_results_index_review.py` (21 tests, each finding as the right behaviour; the first 17 fail on `febaa40`,
  most for the finding's reason: 202 answered, malformed index for ever, "cannot rollback", a sheet listed twice on
  3.51, 404 for a non-ASCII name, a half-built file left; the same-size reading on a coarse clock fails without its
  digest; the AI starts are refused with the words, never started, past the wait, and go when the list is ready).
- `tests/test_results_index_sessions.py` with `tests/results_index_batches.py`: random sessions through the agent's
  Indexes against `load_run` on nastier batches (two identity columns with many duplicates, two "same" columns, error
  and unaligned sheets, printed details, unsure boxes, quotes, `%`, `_`, non-ASCII and identical file names, handwriting
  rows changed, dropped, added, re-spelled or gone, foreign corrections, undo of any earlier action, the Intelligence
  switch); 4 sessions in the suite, 59 more run by hand (`R4_FROM`, `R4_TO`).
- `web/tests/ResultsListErrors.test.ts`: the list errors and the progress words.
- Headless Edge against a private agent (slowed fold-in): Mark verified during an update waits and is done; with a short
  wait, Undo / Mark verified / Copy file names are refused with the words and nothing changes; Evaluate's master-sheet
  dialog says it; a Shift-click range on a changed list selects nothing and says to select again; pages of two versions
  are never drawn. 16 of 16 on this change; on `febaa40`'s screen the range, the pages and the dialog fail.

## Next steps

- **A correction that is the first to see a new reading waits for its fold (stated limit of 2.4.0, fix next; task
  master, 15 November 2026).** Found in the 1-lakh run (1,09,080 sheets, 15 November): one correction, made at the
  moment the finish put the run's handwriting into the record (64.75 min from the click), answered after 49.6 s
  (saved, HTTP 200); 808 other actions through the end of the handwriting, the finish and the move were all under
  1.1 s. Why: `for_change` writes beside a fold only when it finds one already running; this correction was the first
  request to look after `handwriting.jsonl` was written again, so `use()` started the fold itself and, as an action,
  waited for all of it (26 s at that size on a quiet PC; about 48 s beside the finish's files step). No lock a screen
  needs was held meanwhile (the summary and the list's progress answered throughout). The same holds for a bulk action
  or Undo that is the first to look, and for another PC's large edits.json change (an "edits" fold over `SYNC_LIMIT`).
  Stated as: "A correction made at the moment a reading's handwriting is put into a large batch's record can wait until
  the list has taken that reading in: at 1,09,080 sheets about 25 s on a quiet PC and up to about a minute while the
  result files are being written. It is saved. Corrections made after that moment are written at once."
  The fix: `for_change` first makes one non-waiting look under the batch's index lock and, when no task runs and the
  record says the handwriting was written again, starts the fold itself; then it goes beside it as now (its rows'
  places in about 2-3 s). Its test in `tests/test_results_while_updated.py`: `handwriting.jsonl` replaced, the fold
  slowed, a correction made at once returns before the fold ends and is in the list after it. Two cautions: `_state()`
  has side effects (it opens an existing index, resets the verify flag, can raise `Stale`), so on any error the look
  leaves everything to `use()`; and a finished task that carries an error is cleared only by `use()` (which records the
  failure), never by the look.
- **Prepare the list before anyone asks** (the owner, 15 November 2026: why Results cannot show its first rows at once
  when it shows only about 400). Already: the run's watcher starts the batch's build when the bubbles' record is in
  place (`prebuild`, ADR-056 stage 2), so Results opened a while later opens at once (0.46-0.50 s at 1,09,080 sheets);
  opened at that very moment it waits for the build (51.4 s in the 1-lakh run, beside the handwriting; about 25 s on a
  quiet PC). To add: the agent also starts the fold of the run's handwriting when it lands in the record (the finish's
  handwriting step), instead of leaving it to the first request that looks (the 49.6 s correction above). Cost: none
  beyond today's (the same fold runs at the first look anyway; the build already runs beside the handwriting). Needs the
  same care as the `for_change` fix: one non-waiting start under the batch's index lock (when no task runs and the record
  says so), never a wait under a lock a screen's request needs, the finish never waiting for the list.
- **Show the first rows at once when the list is not ready.** While the list is being built, the first page (about 400
  rows in the record's order) is read straight from the head of the record (`sheets.jsonl`'s first lines, their
  handwriting rows and their corrections from `edits.json`) and shown at once; the counts, the filters, the search, any
  other order and the position "n of m" appear when the list is ready. Not offered until then: filters, search, sorting,
  Select all and every action over the whole batch or a selection by filter (bulk actions, Export selected, Copy file
  names), and corrections (a sheet opens to be looked at; its correction waits for the list, or is written beside it
  once the `for_change` look exists). The page says so in one line above the rows: "Showing the first 400 sheets in the
  order they were read. The full list, its counts, filters and search are being prepared: n of m sheets."
- Order for the next round (task master, 15 November 2026): the `for_change` fix, then preparing the list before anyone
  asks, then the first rows at once.

## For the main CRATOR

Port everything with ADR-056 stage 2 (the generic product has the same Results index): the non-success "preparing"
answer and the screen's handling of it, the version on a list resolved by its places, one version per drawn list, the
damage / disk / record classification with one rebuild then memory, the durable build, the "saved" answer after a
written change, the edits digest, the base layer and `apply_edits` split of `overlay_sheet`, the background update of a
big bulk action, the leftovers clean-up, the issue filter as a membership test, Evaluate's Python case folding and
`raw` / `size`, and the build's bounded memory.
