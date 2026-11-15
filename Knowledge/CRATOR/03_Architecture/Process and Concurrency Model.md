---
type: architecture
status: current
platforms: [shared, windows, macos]
last_verified: 2026-11-14
tags: [crator, architecture/concurrency]
---

# Process and concurrency model

- OMR and handwriting (Gemini and/or offline zones) run in separate, equal-priority processes. OMR must never block on Gemini network latency or on offline text recognition.
- The generic OMR process is itself a spawn pool of processes × threads (ADR-012). The handwriting process aligns each sheet once in threads and sends offline crops to its own spawn pool of PP-OCR reader processes (ADR-013); Stop kills the whole tree (Windows `taskkill /T`, Mac `killpg`).
- Offline handwriting (ADR-059): the reader pool grows twice: by the bubble workers' share once the bubbles are
  done, and to every logical processor but two (Balanced) or one (Maximum), at most 16, once the run's JPG copies
  are done too (`jpg.done` in the handwriting stage). The coordinator runs OpenCV single-threaded, hands its threads a
  bounded window of sheets and fsyncs the checkpoint once for many rows; a sheet is reported as read only after the
  fsync that covers its row.
- With the graphics card (ADR-059, `--hwDevice auto`, onnxruntime with DirectML): one more child of the handwriting
  process, the **card process**, holds the only DirectML session (two in one process crashed); the reader processes
  only prepare sheets and re-read near-tie lines on the processor. Coordinator <-> card: one duplex pipe, at most two
  batches in flight, sheets in flight bounded by the 64 sheet threads. A named lock per card
  (`Local\CRATOR-handwriting-card-<LUID>`) keeps one reading per card. A dead, hung or 15x slower card process is
  killed and every sheet in flight is read on the processor; Stop kills it with the tree.
- Inside the card process (ADR-059 step 3): one thread receives and builds the next batches, one runs the card (the
  model with its 96 columns as a second output), one runs the audits on the processor; four batches in flight; the
  process runs above normal priority. Beside it, while the card is the limit and keeps its speed, the reader
  processes read whole sheets as without the card (the hybrid, paced; a quarter of them stay free for the card's
  preparation and re-reads). The card process takes the card's lock only through `processor_beside`, never under the
  reader's own lock (the card hands sheets back to the reader pools under its lock).
- Settings' **Check now** (ADR-059 item 36): a job of the agent (`agent/graphics_card.py`) starts one worker
  (`main.py --hwCheck`, the platform's process-group options) with its own pool of reader processes (the count a run
  uses once its bubbles are read) and the card process, as a run's handwriting process does; the agent ends the whole
  tree on cancel or after 10 minutes. It is refused while a run or a Results reading is active, and a run or a
  reading that starts cancels it first and waits for its tree to end (at most 20 s), so the card's named lock is
  free for the run.
- Printed values read once (ADR-061, SilverZone): the printed-details check, each box's comparison with the
  reading's print library and, when a box needs it, the page's streak map run in the sheet's own thread, before its
  crops go to a reader process (the boxes given are left out of the model's batches; the page is let go before the
  sheet is read). The library is one object per reading, locked only for its bookkeeping (the comparisons run outside
  the lock). None of it runs in the reading's main thread; it shares the handwriting process's processor time (and
  Python's lock) with the aligning and cutting: about 17-23 ms of a thread a sheet, 2.4 times faster on 4 threads.
- The handwriting reader keeps no row in memory: `handwriting.jsonl` is written at the end from the checkpoint
  (`hw_runloop.write_in_order`); its memory is flat over a lakh of sheets.
- Post-run handwriting (`POST /api/runs/handwriting`) is a background job in
  `agent/jobs.py` whose worker is started with the platform process-group
  options (`start_new_session` on macOS). The job registers
  `terminate=ctx.terminate_tree` (`jobs.attach_process`), so **Stop reading**
  stops the worker and its offline reader processes, not only the worker:
  `terminate_tree` calls `terminate_child(proc, wait_for_exit=False)`, which on
  Windows runs `taskkill /PID … /T /F` (then `kill()` if still alive) and on
  macOS sends `killpg(SIGTERM)` once, without the SIGKILL follow-up used when
  waiting. The job then waits up to 15 s for the worker to exit before it puts
  a "read again" checkpoint back, so the worker cannot write after the restore.
- The agent spawns one extra process for grading (`agent/eval_worker.py`) so a
  big evaluation never slows the API. Cancel terminates it; a grading that
  stopped before finishing has its `<name>.tmp-<pid>` files deleted
  (`scoring.pipeline.remove_temp_files`, only those exact names, retried for a
  few seconds while the file is still locked).
- A sheet run has three parts in the run's watcher thread (ADR-056). **Preparing**: `POST /session/{id}/run` answers at once (state `running`, `omrState: preparing`); the thread lists the scans folder once (`sheet_list.list_sheets`, said as `Finding sheets: N found`), checks the batch with every sheet, makes the output folder ready and writes `sheets.txt`, which both readers read (`--sheetList`). **Reading**: the bubble reader (always `--skipExport`) writes each record as it is read (`record_sink.py`) and commits `sheets.jsonl` at the end; the handwriting reader runs beside it. **Finishing** (`state: finalizing`): the batch is registered (in Results), then `main.py --finish` writes the result files in steps (`finish.py`: handwriting, check, files, access), one sheet at a time, recording each step in `.crator/finish.json`.
- Their progress is independent. The finish starts only after the required child work reaches a terminal state.
- Fast child exit must not expose `done` before the finish process exited. A finish that fails or is stopped leaves the run `done` with `finishError` (the record is in place; Save result files writes the files again).
- Stop/Quit cancels the listing, the readers, the finish process and watchers; a run stopped before its record is committed leaves no batch folder and no staging record. On Mac, each worker has its own process group so descendants terminate together.
- The run's very last act is `agent/run_end.after_run(batch_dir, run_id, scans_dir, choice, outcome, wait_for)`, the seam for work that starts after a run (the scans move, ADR-057).
- Duplicate starts are rejected atomically before outputs are prepared.
- Gemini request concurrency is independent of OMR workers and remains bounded by its supported range.
- Runtime CPU budgeting reserves known JPG work and headroom for Gemini crop/alignment, offline handwriting readers (2–8 processes when used, more once the bubbles and JPG copies are done: ADR-059) plus the local agent/system, then offers the remaining safe OMR range. This is not CPU affinity and does not “block Windows cores.”
- Threaded OMR collection preserves deterministic input order.
- macOS diagnostic display levels 2–6 deliberately override OMR processing to
  one worker because OpenCV GUI windows are not thread-safe. Normal levels 0–1
  continue to use the requested clamped worker count; this exception does not
  serialize ordinary production OMR or Gemini.

Relevant decisions: [[Knowledge/CRATOR/05_Decisions/ADR-003 - Independent OMR and Gemini Processes|ADR-003]] and [[Knowledge/CRATOR/05_Decisions/ADR-004 - Runtime CPU Budget|ADR-004]].
