---
type: challenge
status: resolved-pending-mac-rerun
platforms: [shared, windows, macos]
last_verified: 2026-10-04
tags: [crator, challenge/handwriting, challenge/concurrency]
---

# Handwriting reading challenges

Generic-platform handwriting (Gemini and the offline PP-OCR reader), solved in
owner review round 3 (4 October 2026, `c6863d7`). Design:
[[Knowledge/CRATOR/03_Architecture/Gemini Contact Pipeline|Gemini Contact Pipeline]],
[[Knowledge/CRATOR/05_Decisions/ADR-013 - Zone Codes and ICR|ADR-013]],
[[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014]].
Windows-verified; the process-tree stop still needs an actual-Mac check
([[mac_updates]] CHG-20261003-07, CHG-20261004-02).

## Separator characters flagged correct names as "unclear handwriting"

- **Symptom:** on the owner's 1,289-sheet EBSR batch the offline reader flagged
  88 names "Handwriting unclear"; 59 of them only because of a word gap or a
  `.`, `'`, `-` or `,` while every letter scored 0.94 or more.
- **Root cause:** a value's confidence was the minimum CTC probability over all
  decoded characters, and gaps and punctuation get low probabilities that say
  nothing about whether the letters were read.
- **Not chosen:** lowering `LOW_CONFIDENCE` (0.90) for every character; it
  would also hide genuine letter misreads.
- **Fix:** `handwriting_local.SEPARATORS` leaves ` .'-,` out of the confidence
  of `name` and `text` fields; the other text kinds (`digits`, `email`,
  `alnum`) skip only spaces, because a dot or hyphen there is data.
- **Evidence:** 88 → 29 flags on that batch (the 29 are misreads, shifted or
  crossed-out names), no sheet newly flagged, no value changed.
  `tests/test_icr_handwriting_local.py::test_word_gaps_and_initial_dots_do_not_flag_a_name`
  and `::test_unsure_letter_still_flags`.
- **Do not regress:** a low-probability letter must still flag the value; never
  drop separators from fields where they are data.

## A stopped reading lost everything it had read

- **Symptom:** **Stop handwriting only** (or a handwriting crash) during
  processing left every handwriting column blank, and reading again re-read,
  and re-paid Gemini for, sheets that had already been read.
- **Root cause:** `handwriting.jsonl` is written only at the end of a full
  pass; the rows read so far existed only in the checkpoint in the worker's
  stage folder, which was not carried into the run record.
- **Fix:** the agent's finaliser calls `handwriting.keep_partial_results`: it
  writes the checkpoint's latest rows into `.crator/handwriting.jsonl` and
  copies the checkpoint beside it; the finished panel says "Handwriting reading
  stopped after N sheet(s); what was read is kept." Results then offers
  **Continue reading handwriting (n left)**, and a post-run reading with no
  checkpoint seeds one from `handwriting.jsonl`, so only unread or failed
  sheets are read.
- **Evidence:** `tests/test_handwriting_partial.py`;
  `tests/test_results_round3.py::test_retry_after_processing_starts_from_the_rows_already_read`
  and `::test_continue_after_a_stopped_reading_resumes_from_the_checkpoint`.
- **Do not regress:** a stop never discards rows already read; nothing is read
  twice unless the user chooses **Read handwriting again…**.

## Cancelling a post-run reading left reader processes running

- **Symptom:** stopping a handwriting reading started from Results ended the
  handwriting worker, but its spawned offline reader processes could keep
  running and using the CPU.
- **Root cause:** `jobs.cancel` called `process.terminate()` on the worker
  only; the reader pool's spawned children are separate processes.
- **Fix:** the job registers `jobs.attach_process(job.id, process,
  terminate=ctx.terminate_tree)`; the worker starts with the platform
  process-group options. `terminate_tree` → `terminate_child(proc,
  wait_for_exit=False)`: Windows `taskkill /PID … /T /F` (then `kill()`), macOS
  `killpg(SIGTERM)` on the worker's session group. The job waits up to 15 s for
  the worker to exit before restoring a "read again" checkpoint.
- **Evidence:** `tests/test_followups_round3.py::test_stopping_a_reading_stops_the_readers_it_started`,
  `::test_jobs_cancel_uses_the_terminator_given_with_the_process`,
  `::test_a_running_reading_is_found_again_and_can_be_stopped`.
- **Do not regress:** any job whose process spawns children must pass a tree
  terminator. On a Mac, confirm with `pgrep -fl CRATOR` after Stop reading
  (pending).

## A half-written checkpoint line swallowed the next row

- **Symptom:** a reading stopped while writing a row left half a JSON line at
  the end of `handwriting.checkpoint.jsonl`; the next reading's first row was
  appended to it, so both lines failed to parse and that sheet's result was
  lost. A checkpoint cut inside a multi-byte character could also break the run
  summary.
- **Root cause:** appending assumed the file ended with a newline; strict UTF-8
  decoding of a file another process may be writing.
- **Fix:** `handwriting.end_partial_line` adds the missing newline before any
  append (`run_handwriting_extraction`, `keep_partial_results`,
  `keep_earlier_values`); every reader skips an unparseable line;
  `runstore.handwriting_progress` decodes the checkpoint leniently
  (`errors="ignore"`).
- **Evidence:** `tests/test_results_round3.py::test_a_half_written_checkpoint_line_does_not_swallow_the_next_row`,
  `tests/test_followups_round3.py::test_summary_survives_a_checkpoint_cut_inside_a_character`.
- **Do not regress:** treat the checkpoint as append-only and possibly
  truncated; never rewrite it in place while a worker may be writing.

## Related code

`src/generic/handwriting.py`, `src/generic/handwriting_local.py`,
`src/generic/runstore.py` (`handwriting_progress`), `agent/api.py`
(`/api/runs/handwriting`, `/api/runs/handwriting/job`), `agent/jobs.py`,
`agent/app.py` (`terminate_child`, finaliser).
