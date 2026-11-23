---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-24
tags: [crator, decision/adr, process, handwriting, ai, google-batch, progress, jpg-copies, ux, silverzone]
---

# ADR-067: The Process tab made plain: one handwriting choice, one run panel, a folder for the JPG copies

- Status: built and tested in source on 23-24 November 2026 (branch `wp-u` from `wp-s` `b16ea39`, for 2.5.1; work
  package WP-U). The owner approved the design shown in the mock-ups on 23 November 2026.
- Builds on ADR-051 (the Google batch), ADR-054 (JPG copies on Process), ADR-056 (large runs, the finish in steps),
  ADR-057 (scans moved), ADR-059 and its addendum (the processor split), ADR-063 (upside-down copies), ADR-066 (the
  Correction decided by AI in the batch). The Guide's chapters are WP-GD's (from `GUIDE_SPEC.md` in WP-U's work folder).

## Context

The owner's words (23 November 2026), on the Process tab: "Processing box should be on top instead of conversion";
"only one time elapsed beside processing for all processes ... the timer should run till all processes are done";
"each process: scanning, conversion, handwriting check, etc should have its own speed and time left"; "a place to store
the compressed images, the default is where it is now"; "when the processing for one thing is complete eg compressed
images or omr, it takes a lot of time to tell its complete, it feels stuck there"; and on the handwriting options:
"after selecting offline only, I can still select Read offline first, then send to AI too. Then what's the meaning of
offline only ... these options are very confusing and overlapping ... the explanations ... are too long and
complicated, hard to understand by anyone working in the office ... Make no mistakes."

What WP-U found (phase 1, measured on a private agent with 300 hard-linked MBDL001 sheets, AI blocked):

- **Nine combinations, five runs.** Handwriting (As set in the template / Offline only / Off) x the switch "Read
  offline first, then send to AI" x "When the batch is done" (Google batch, half price / Unsure sheets now / Later)
  gave nine combinations on the owner's template but five different requests. "Offline only" with the switch on sent
  the same request as his default: every sheet to Google. "Later" was Offline only. AI decided the Correction only in
  the batch (ADR-066 decision 7), silently not with Off, AI at once or Unsure sheets now. Lines under the choice of
  220 and 376 characters; Decide's description 866.
- **A wrong worker count.** In the owner's mode the screen asked the agent for the worker split of a reading with AI
  (it took the readers from "As set in the template") while the request read on this computer (the switch): with JPG
  copies on, 6 processors got 1 bubble worker instead of 3, 8 got 2 instead of 4, 12 got 5 instead of 7 (16 and more:
  the agent's clamp hid it). Its line also said "while it is also reading handwriting with AI".
- **"Stuck at the end", measured** (seconds after Start): the JPG copies were all made at 8.3 s and the panel showed
  "300 of 300 images" with Stop until 25.9 s: the job waits for the reading's end to turn upside-down copies (ADR-063)
  and the words saying so were never shown (the screen asked for the status without its logs); after the last bubble
  sheet the handwriting ran 10.5 s more while the big figure said "300 of 300 sheets" and Sheets / min decayed to "-";
  "Sent to AI in a Google batch" showed while the batch was still packing, and nothing of the sending (19.3 MB for
  300 sheets: about 2.4 minutes for 2,727 at the owner's measured 1.2 MB/s) or of Google's reading was shown; the
  finished panel's time was the bubble reading's only. The finish (0.75-1.8 s), the scans move (0.5 s) and the
  screen's polling (0.25-0.9 s behind the agent) were not the cause. With 2.5.1's copies below normal priority the
  copies end last instead (209 of 300 at the reading's end), and the moves wait for them.

## Decisions

1. **One handwriting choice** (`web/src/lib/handwriting.ts` `runPlan`, `handwritingRows`; `web/src/components/ChoiceList.tsx`),
   three rows with the product's bubble, one line each: **With AI check** (Recommended) "Google AI checks every sheet.
   Paid; files a few minutes later."; **Without AI** "Free. Nothing is sent from this computer."; **Don't read**
   "Handwriting columns stay empty.". Lines that apply only to a template (a box only AI can read; a correction window
   checked with AI and a choice that leaves it to this computer; no AI key; nothing readable here) are said under it.
   The template is not touched: each box's Read with and the window's Check with AI keep their meaning.
2. **Requests as before.** With AI check is the Google batch after a reading on this computer (engine `local`,
   `aiAfter=batch`), or AI during the reading (engine `template`) when Settings say **During the reading** or nothing
   can be read on this computer (a batch needs a reading here first); Without AI is engine `local`; Don't read `off`.
   No agent change was needed for the choice.
3. **Settings > AI: When AI checks the handwriting**: **After the reading** (Half price; default) / **During the
   reading** (Full price; "Corrections are checked without AI"). **Processing performance** is only in Settings.
4. **The worker split comes from the same plan as the request** (`runPlan(...).budget`, used for `GET /system/paths`):
   the two can no longer disagree.
5. **Saved choices** (preferences rule 6, `web/src/lib/handwritingMode.ts`, `store.tsx`): made once into the one choice
   with the same request, except (a) **Unsure sheets now** (no longer offered; Results keeps Read with AI): With AI check
   after the reading, with a one-time notice (owner, 23 November 2026); (b) on a template whose every box needs AI (the
   built-in Olympiad 50; not the owner's), Offline only with the switch (read as Off there) now reads those boxes with
   AI during the reading, and As set + the switch + Later (AI during the reading there) now reads nothing. Without a key
   As set + switch off sent engine `template` and now `local`: the same reading (the finished panel no longer says "AI
   is not set up"). The earlier fields are written in step, so an older build does the same run.
6. **One run panel** (`web/src/components/RunPanel.tsx`, `web/src/lib/runParts.ts`) at the top of the right column:
   rows Reading sheets, Handwriting, JPG copies, AI check (Google), Result files, Moving the scans (only the run's),
   each with its count, bar, speed over the last 30 s (a part's own average when the screen opens mid-run), rounded time
   left, what it does or waits for, and "Done in ..."; ONE clock from Start until the last part, Google's answers and
   the files they bring included (owner's decision), then frozen ("in all"); titles Preparing, Processing, Finishing,
   Sending to Google, Waiting for Google, Done; "The reading is done. You can start the next batch; this one finishes by
   itself, and Results shows it." while only the AI check is left. The JPG copies panel is gone; the Scans after reading
   panel shows only what needs doing. Coming back to Process (the app still open) shows the last run while anything of
   it goes on and for 30 minutes after it ended (a day when it sent a Google batch, which may still be at Google), then
   the Ready list: the run is followed to its end without yesterday's run hiding the Ready list.
7. **Agent** (no change to what is read): status.json `times` (start, reading, readEnd, handwritingEnd, finishStart,
   finishEnd, aiStart, end); the JPG job's `stage` (copying / waiting for the reading / turning), `started`, `made`,
   `ended`, sent without the logs; the reader's "Saving the readings" line between its last sheet and its record; a
   finish with `--noFiles` says "Checked; the result files are written when AI's answers are in"; the template summary's
   `correctionAi`.
8. **Save JPG copies in** (SilverZone): a folder picker under the tick, remembered; empty = Compressed Files in the
   output folder as before; the chosen folder holds the bundle folders itself. One rule
   (`src/generic/result_files.py` `copies_folder_problem`) used by the plan (`copies=`, answer `copiesProblem`), the run
   and compress-only (`copiesDir`) refuses the scans folder (inside or around it), the output folder itself, CRATOR's
   own folders, Processed_files / Error_files and the folders the scans are moved to. Results never reads the copies.
9. **Words**: "offline" -> "on this computer", "unsure" -> "unclear", "batch" only for the scanned batch, no
   "Intelligence" on Process; the drawer, designer, test window, Results filter and the correction window say the new
   choices; a box set to Offline is no longer said to be "never sent to AI" (the batch sends its unclear values, a 2.5.0
   wording error); Decide's text is one line (its rules in the Guide).

## Verification

- `tests/test_process_tab.py` (10 tests, 13 cases): the copies rule, the plan's answer, copies with a run and alone into a chosen
  folder, the refusals, the default unchanged, the times in order, the JPG stage without logs, the reader's line before
  its summary, the finish's words with and without `--noFiles`, `correctionAi`, and the owner's mode getting the offline
  split from the agent on 6, 8, 12 and 16 processors.
- `web/tests/ProcessPlain.test.ts`: the old screen's request builder against `runPlan` for 6 templates x key x 18 saved
  choices (216 cases): identical but the listed changes; the worker split for every choice equals the reading of the
  engine sent; the lines; the migration both ways; the run panel's rows, titles, clock (running until Google's answers,
  frozen at the last end), the "stuck" words, speed and rounding. AiBatch and ReadingSettings tests follow the new
  words. Web 9 + 148, `tsc`.
- Headless (Edge, private agents, AI blocked by a dummy key, a dead proxy and a socket guard), the owner's template
  copy: the run requests the 2.5.0 screen and the new one send for the 18 saved choices x key x JPG copies (custom
  workers) and x JPG copies (Balanced, key set): 108 pairs, 80 byte for byte the same; the 28 others are the listed
  changes only (Unsure sheets now: 8; without a key As set + switch off: engine `template` -> `local`, 6; Balanced
  workers: 14, the old screen's number for an AI reading, against 10, the offline split, with JPG copies, and 16
  against 13 without; the other Balanced pairs differ only because the old screen ran on an agent of 45cee22, whose
  split above 16 processors b16ea39 changed). Real 300-sheet runs on the new code (4 processors): every row moved and
  ended as designed; the JPG row said "All made. Waiting for the reading to end ..." from 7.5 s to 24.4 s, while the copies waited;
  the clock went on through "Sending to Google" (Google refused by the guard); the copies landed in the chosen folder;
  compress only showed the JPG row alone and the copies in the chosen folder.

## For the main CRATOR

Port (generic): the one choice made from the main's Handwriting (As set in the template / Offline only / Off) and its
"Send unsure sheets to AI" switch and automatic checkbox, which have the same contradiction (Offline only with the
switch sends unsure sheets to AI): With AI check = the main's unsure pass after the reading (or AI during the reading),
Without AI, Don't read; the request and the worker split from one plan (the same wrong split exists there); the run
panel with its rows, rates and one clock (without the JPG copies, Google batch and moves rows); the agent's `times`,
the reader's "Saving the readings" line. Not to port: Save JPG copies in, the Google batch rows, the correction words
(SilverZone only). `Update_this.md` item 49.
