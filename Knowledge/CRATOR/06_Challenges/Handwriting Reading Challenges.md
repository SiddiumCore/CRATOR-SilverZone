---
type: challenge
status: resolved-pending-mac-rerun
platforms: [shared, windows, macos]
last_verified: 2026-11-01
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

## Offline handwriting finished long after the bubbles (1 November 2026)

Owner: "OMR is getting processed very fast and we have to wait for the writing part to be processed." Measured on his
EBSR002 (1,289 sheets) with the template EBSR0021278 (five offline boxes), i7-14700K (8 performance and 12 efficiency
cores, 28 logical), through the agent: bubbles done at 9.0 s, handwriting at 30.8 s; 7 reader processes (a quarter of
the machine) kept reading for 21.9 s after the bubble workers had stopped.

- **Fix:** the agent passes `--hwProcessesAfter` (the reserve plus the bubble workers, at most 16 and below the
  processors); once the bubble reading's `.done` marker appears the reader adds a second process pool up to that
  count (`LocalZoneReader.grow`), when at least 8 sheets per added process are left. Work goes to the pool with the
  least work per process. Result: 27.5 s (twice), every value identical (`tests/test_handwriting_grow.py`).
- **Why not more:** the cost is the PP-OCR recognition model, about 22 ms of one core per box (113 ms a five-box
  sheet); cutting the boxes takes 4 ms and the checkpoint 2 ms. Alone, the reader reads 52 sheets a second with 7
  processes, 64 with 16 and the same with 24: each process slows from about 135 to 250 ms a sheet once the 8
  performance cores are taken. Batching lines of several sheets into one model run was no faster (113 against 109 ms a
  sheet) and changed 7% of the texts (padding), so it was not used. A faster reader needs a lighter or quantised
  recognition model, which must be validated for accuracy first (not done; the owner puts accuracy first).

## A blank box drawn below its line came back unclear (1 November 2026)

Owner: "I put the box a little bit down so that i get all the characters like g and all. But ai treat this as unclear".
His MBDL001 e-mail zone (481 x 65 page px) holds the printed box in rows 6-41. The reader keeps a vertical line out of
the ink only when it runs 85% of the zone's height, so the box's sides were ink; nothing was read; the blank box was
flagged (1,673 of 1,804 blank e-mail boxes). The unsure-AI pass then kept the flag, because it replaced only boxes AI
returned text for and AI answers a blank box with "".

- **Fix:** `empty_box` (`handwriting_local.py`): a printed box shorter than the zone (two horizontal lines over 80% of
  its width that start and end together, sides at their ends) whose inside holds at most 20 page px of ink, no speck
  over 10, at a finer threshold than the reader's, makes an "ink, no text" box blank. The AI pass clears the flag of a
  box AI is sure is empty when the offline reading is empty too
  ([[Knowledge/CRATOR/05_Decisions/ADR-043 - Empty Printed Box and Keyboard Review|ADR-043]]).
- **What did not work:** treating the short sides as printed lines in the ink mask (it also moves the crop of written
  boxes: 1,131 values changed, one cut short unflagged); deciding blank from the reader's own ink (dark lines set its
  threshold, so faint pencil vanished: 26 written boxes made blank); sides anywhere between two lines (a written
  "III" with bars passed as a box).
- **Result:** MBDL001 2,146 and EBSR002 ("Testing it now") 42 blank boxes no longer flagged, nothing else changed.
  A letter tail from the line above that reaches into the box still flags it: from inside the box it cannot be told
  from writing.

## A dash for "none" read as I, =, 1 or _ (1 November 2026)

MBDL001's sheets are pre-printed (school, name, class, section); a sheet without a section has a printed "-", a solid
12-13 x 7 px bar. PP-OCR, given one bar in a box, read it as I, =, -, 1, m or a with a confidence of 0.0-0.25 (285
flagged); hand-drawn dashes in empty WhatsApp and e-mail boxes went the same way (92).

- **Fix:** `lone_dash` reads one flat, even stroke with nothing else in the box as "-", unflagged; the AI prompt
  answers such a box "-" too ([[Knowledge/CRATOR/05_Decisions/ADR-043 - Empty Printed Box and Keyboard Review|ADR-043]],
  addendum).
- **What the shape test must not take for a dash, each seen on a real box:** a stroke beside faint writing (only the
  dark stroke is "good" ink at the reader's threshold: check the rest at a finer one); the loop of a g from the line
  above, cut by the box's top line; marks at the zone's edge or below the box; a class "10" whose faint 1 runs the
  box's full height (it passed as a "scanner streak" while streaks were any 85%-high run); a small "m" (stems and
  tops alternate 10 and 3 px: compare the longest run with the shortest, not with the median).
- **Not solved offline:** print showing through from the back of an empty box (80 px, largest 32) looks like faint
  writing (a real faint "A…": 104 / 26); it stays flagged, and AI's sure blank clears it.

## Related code

`src/generic/handwriting.py`, `src/generic/handwriting_local.py`,
`src/generic/runstore.py` (`handwriting_progress`), `agent/api.py`
(`/api/runs/handwriting`, `/api/runs/handwriting/job`), `agent/jobs.py`,
`agent/app.py` (`terminate_child`, finaliser).
