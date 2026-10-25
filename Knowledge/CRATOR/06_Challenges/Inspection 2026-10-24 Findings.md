---
type: challenge
status: committed-not-released
platforms: [shared, windows]
last_verified: 2026-10-25
tags: [crator, challenge/inspection, review]
---

# Inspection of 24 October 2026: findings, fixes and decisions

The read-only inspection `OMR_launch/inspection.md` (written on 24 October 2026 by another agent; untracked, the
owner's file) lists 64 findings (U1 to U12, A1 to A4, W1 to W6, S1 to S7, D1 to D11, Lc1 to Lc10, E1 to E8, P1 to
P6). Atlas triaged every one on 24 and 25 October 2026 against the code, git history, this vault and the owner's
chats, fixed those that are right and safe, and left the rest with a reason or a question: 38 fixed (E5 and D9 in
part; Lc3 is A2; P1 and P4 after the validation session), 15 kept with their reason, the rest waiting for the owner.

**State: committed, not built, not released.** Committed and pushed to `launch` on 25 October 2026 as `3f7368f`
(source, tests, notes) and `ccf3f41` (UI build). P1 and P4 (validation session, 25 October 2026) were committed and
pushed the same day as `8d6f476`. The fixes reach users with the next release (see [[Current_Progress]]).

Owner instructions for this work (24 October 2026, verbatim):

- "think for each fix, did we have a good reason for this or not. If you genuinely think the finding is right, fix
  it, fixing it should not break anything, document everything. Make no mistakes. If you have question ask me."
- "Also please ensure not to put any limits that hinders the user experiance in any way. If it does, then don't
  put the limit"
- On per-sheet saving (E5): "Saving each sheet should not at all increase the delay and lower the speed, if it does
  think of another solution"
- Answers of 24 October 2026: run the full suite (1b); fix U2, U4, U5 in the next release and freeze the launcher
  (2a); a validation session for E2, P1 and E8, no reading change now (3a); Multiple marks and Invalid in Excel, CSV,
  report card and the app (4a).
- Answers of 25 October 2026 to the report: "1 A 2 A 3 A", that is: commit and push the fixes to `launch`; hold the
  reading validation session for E2, E8, P1 and P4 now; look into the lower absolute speed (below) later, read-only,
  on an idle PC.
- Answers of 25 October 2026 to the validation report: "1. A 2. A", that is: commit and push P1 and P4; leave E2 for
  now and revisit it if a customer has this problem.
- Answers of 25 October 2026: "1. all the three sessions are done you are free to test 2. Whatever you think is best
  3. a 4. a" (benchmark approved; E1 left to Atlas; keep the launcher's waiting message; keep Lc1 on the PC side).

These rules are also in [[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]].

## Fixed (source)

| Id | What was wrong | Fix |
|---|---|---|
| U1 | The update helper's loopback health check obeyed the Windows proxy: every in-app update rolled back on proxy PCs. | `agent/updater.py` `open_loopback` (no proxy) for `_healthy` and `agent/run_server.py` `existing_agent_is_running`. Takes effect from the update after the fixed version (the helper is the old installed agent). |
| U2 | A deleted "previous" version folder stopped start-up, in-app updates and the installer's repair. | Only the active version must exist; the previous one must stay a safe reference: `agent/update_files.py` `validate_pointer`, the launcher (`crator_launcher.c`, also the journal's old previous) and the installer (`crator.iss` `ReferenceSyntax`). Launcher change: see U5. |
| U3 | A helper failure before the journal left no CRATOR running and said "The previous CRATOR was restored". | `agent/versioned_update.py` `restart_unchanged` starts the verified installed copy again; message "The update could not be installed. CRATOR was not changed." |
| U4 | The launcher gave up after 60 s ("Please reinstall CRATOR") while an update held the lock for minutes. | It keeps waiting; after a minute it says once "CRATOR is installing an update. This can take a few minutes, and CRATOR opens when it is finished." with OK (keep waiting) and Cancel. Owner, 25 October 2026: keep the message. |
| U5 | The launcher was rebuilt for every release with whatever compiler was newest, so one compiler change would make every in-app update stop at "install from the website". | Frozen launcher: [[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037]]. |
| U6 | The update wait never forgot a process id; a reused id meant a false "CRATOR is still running" and a rollback. | `agent/update_processes.py`: ids that exited or now run another program file are dropped (`process_programs`, recorded at hand-over). |
| U7 | A copy installed ahead of the feed saw "This update is older ..." instead of "up to date". | `updater._eligibility` answers "current" first. |
| U9 | Install roots on a share (`\\?\UNC\...`) failed the inherited-lock check. | `agent/update_files.py` `dos_path`. |
| U12 | The recent-results list used one fixed temp name and silently replaced a damaged file. | `agent/registry.py`: a temp name per writer; a damaged file is kept as `recent_runs.bad.json`. |
| A1 | Template save, duplicate, import, export and the answer-key import ran on the event loop; the UI could show "reconnecting". | `run_in_threadpool` in `agent/api.py` and `agent/api_eval.py`. |
| A2, Lc3 | Demo scans reserved for a start that was then refused were lost. | `agent/app.py` `start_run` returns them (a zero-used seal) on every refusal after the ticket. |
| D1 | A print-time serial step of 0 or below printed the same or negative numbers without a word. | Two warnings in the print check (`src/design/print_jobs.py`). No new limit. |
| D2 | Print planning, print start and data-list parsing ran on the event loop. | `run_in_threadpool` in `agent/api_design.py`. |
| D3 | The page plan built rows x copies in memory first. | `src/design/render.py` `PagePlan`, a lazy sequence. No page cap. |
| D5 | Lint allowed corner markers outside the band where reading looks for them. | A warning (not an error) in the designer and the print check when inset plus size passes a fifth of the page height minus 1 mm (`src/design/model.py`, code `marker_reach`). |
| D7 | The print preview always showed `{copy}` = 1. | `render_page_png(copy_index=...)`, passed by `/api/print/preview`. |
| D8 | A "- " line in an instructions box with Bullets off printed its bullet over the first letter. | `src/design/layout.py`: the indent follows the line's bullet. |
| D9 | The design fallback thumbnail dropped the template's logo. | `src/generic/thumbnails.py` passes the template folder. The other half (user thumbnails look unlike built-ins) is cosmetic: not changed. |
| D10 | Saving a design again reset the template's created date. | `src/generic/library.py` keeps the saved date. |
| D11 | Print-check row numbers skipped empty rows, so they did not match the file. | `src/design/print_jobs.py` `DataRows` / `row_numbers`; the upload stores each row's file number (`lines`); lists uploaded before keep positions. |
| E1 | Bubble sums from the 32-bit integral image went wrong on pages above about 8.4 million pixels. | `src/engine/marks.py` `_box_sums` combines the four corners in 32 bits, then widens. Identical on smaller pages. |
| E3 | The end-of-run record swap failed after two tries while a reader held a file. | `src/generic/run_folders.py` `swap_in_record` retries with growing pauses up to 30 s. |
| E4 | A result file open in Excel turned a finished run into "error". | `build_outputs(keep_locked=True)`: that file keeps its old contents and the run ends done with the warning "<file> is open in another program (Excel?), so it still has the previous results. Close it, then click Save result files on the Results screen." |
| E5 (part) | A worker-process failure late in a batch read the whole batch again. | `src/generic/runner.py`: what the processes read is kept and only the rest is read with threads. No per-sheet saving, no speed cost. Stop and crash: see below. |
| S1 | Correct / Wrong / Blank left out multi-marked and invalid answers. | Multiple marks and Invalid: in Excel and the report card when any student has one, in the CSV always (the last two columns), in the app's student dialog when present (`excel_results.counted_columns`, `pipeline.py`, `report_pdf.py`, `api_eval.py`, `ResultsTab.tsx`). |
| S3 | Stop during the checked-sheet stage became a warning and grading went on. | `src/scoring/pipeline.py` re-raises the caller's stop. |
| S4 | The child's final "done" could be lost. | `agent/api_eval.py` reads the queue once more after the child exits. |
| S6 | The chart coloured the band holding the pass mark as below it. | `report_pdf.bands_below_pass`: only bands wholly below. |
| Lc2 | A demo PC whose clock is 6 h or more ahead lost scans on every start. | `src/licensing/manager.py` seals the unused ticket and says "The date or time on this PC is ahead of the real time. Correct it, then start the batch again. The scans reserved for this batch go back to your demo." |
| Lc4 | The integrity banner flashed "changed or damaged" during a retry pause. | `src/licensing/integrity.py` publishes the result after the retries. |
| W1 | Buttons were never disabled while busy; Start could start two runs. | `ui/index.tsx` `Button` keeps `disabled` while loading; `ProcessPage` start guard. No server-side folder lock (no new limit). |
| W2 | Fire-and-forget calls failed silently and counted as UI crashes. | `.catch` with a toast ("Could not open the folder" and others) in ProcessPage, ResultsPage, ToolsPage. |
| W3 | One failed status poll left "Grading..." or "Page N of M" stuck. | `api/platform.ts` `getJobPatiently` retries a moment without an answer for up to a minute; a lost job is cleared (EvaluatePage, PrintPage). |
| W4 | Review shortcuts acted behind an open menu. | `ResultsPage` ignores them while a `[role='menu']` is open. |
| W5 | Overlapping sample tests could show an older calibration's answer. | `TestDialog` keeps only the newest answer. |
| P1 | The marker size search (11 sizes in four corners) was most of the time per sheet. | Each batch learns its marker size from its first clear sheet; every sheet tries that size and its two neighbours first and keeps it only when it clearly wins, else the full search ([[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]]). 0 different results on 9,087 sheet reads; speed in [[Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25|Reading validation]]. |
| P4 | The handwriting reader listed its staging folder every 50 ms, a fifth of a core with thousands of waiting sheets. | `src/generic/handwriting.py`: it waits at least 20 times as long as the last listing took (unchanged up to about 2,500 files). |
| W6 | Six small UI races. | Done without counts shows Finished (not "Stopped with an error"); a run started before the agent's limits arrived no longer uses 8 workers; the demo seal poll cannot replace newer counts; the Process screen attaches only to processing runs (not a JPG compression); Evaluate Save keeps a change typed during the save; a second confirm question answers the first with Cancel. Before the agent's limits are known, Balanced lets the agent choose, Maximum asks for the most it allows and Custom sends the chosen number (the agent clamps each). |

## Not changed, with the reason

| Id | Why |
|---|---|
| A3 | The inspection's own note: not a cost today. |
| A4 | `peek` runs before the folder is registered: it warns before processing into a folder. |
| S2 | Deliberate and documented (Guide 04-evaluate: two bubbles in one digit column is an invalid answer). |
| S5 | `meanMarks` over all students is the scoring oracle's definition (`tests/test_scoring_oracle.py`); the reliability method is a statistical choice. |
| S7 | The late column-width call keeps legend labels such as "Multiple marks" readable. |
| E6 | A blank column with a low margin is how a faint unread mark shows; trimming it away would hide a shortened ID. |
| E7 | Skipping files named reference or thumbnail could drop a real scan; today an error row is visible. |
| D6 | Cosmetic (the engine uses the integer); changing the compile output rewrites every template for no reading gain. |
| Lc1 (PC side) | Deliberate: an imported licence file may lower the last-seen time so a PC whose clock was ahead can recover (`tests/test_licence_attacks.py`). Owner, 25 October 2026: keep. |
| Lc6 | The rate limits are the [[Knowledge/CRATOR/05_Decisions/ADR-028 - Self-serve Free Demo|ADR-028]] values. |
| Lc7 | The CA's call; the Worker README documents the odd paisa in SGST. |
| U10 | The value is the number of offline handwriting reader processes (`--hwProcesses`); at least one is needed or handwriting is never read. |
| P5, P6 | The inspection's own measurements: not worth the risk, and not a cost. |
| E8 | Measured on 8,115 pages: always choosing "the size with the best worst corner" changes the size on 41 sheets that read today, and among small sizes it picks filled bubbles over the real mark ([[Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25|Reading validation]]). |
| P2, P3 | Not separate findings: P2 is E5, P3 is A1 and D2 (fixed above). |

## Waiting for the owner

| Id | What it needs |
|---|---|
| E2 | Validated on 25 October 2026 and not kept: three versions of a rescue for sheets that fill less of the scan each turned at least one correctly refused sheet (one of the owner's EBSR002 sheets) into a sheet read with a wrong frame. Owner, 25 October 2026: leave it until a customer has this problem; the stricter proposal is in [[Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25|Reading validation]]. Above a 15 to 20% border the markers leave the searched corner regions anyway. |
| E5 (rest) | Keeping the read sheets when Stop is clicked (today Stop means "start again from the beginning") and resuming after a crash or power cut (the run already journals `sheets.jsonl`). Product decisions; must cost no speed. |
| D4 | Regenerating the built-in designer preset images (writes into the repository; `reference.jpg` feeds ADR-035's page check). |
| U8 | A signed launcher hash per asset in `release.json`, so a PC knows before the download that it needs the installer. Changes the feed format and the signing step. |
| U11 | A message when another program holds port 5757 (today CRATOR does not open and says nothing). Needs a check that a second click on CRATOR while it starts is not called a port problem, and a Mac counterpart. |
| Lc5 | The licence state file is tied to the exact PC fingerprint while the lease accepts 2 of 4 parts, so a cloned disk or a Windows reinstall drops pending refunds. A licensing security design choice: verify with the same tolerance, or key it on the install and PC ids. |
| Lc1 (server half), Lc8, Lc9, Lc10 | Worker or website deploys: a signed expired lease on renewing an expired dated key; an index for the audit query; read-before-write rate limits; streaming film byte ranges. |

## How it was verified (25 October 2026)

- Tests: `tests/test_inspection_fixes.py` (48 tests) plus updated `tests/test_run_server.py` and
  `tests/test_versioned_updater.py`. Run against the old code as well, these new tests fail there and pass now: the
  refunds (A2, Lc2), U2, Lc4, E5, U12, D5, D7, D8, D9, D10 and D11; the E1 test also proves the old arithmetic wrong on
  a large page, U1 has a control test with a real local server, and the U2 launcher tests (compiled from
  `crator_launcher.c` and run on a hidden desktop) fail with the committed launcher source. Full suite on 25 October
  2026 (04:08 to 04:21 IST, after the last source change): **11,334 tests, 0 failures, 0 errors, 11 skips** (the
  known ones; baseline 11,290), including the 35 native launcher tests of `tests/test_launcher.py`; then the 6 native
  U2 tests added afterwards: 6 of 6.
- Speed, the owner's rule of at most 2%: `tools/bench_speed.py`'s command, old (HEAD) and new swapped in place,
  3 alternating rounds, each the best of 2 attempts per worker count, the table shows the mean of the 3 rounds; idle PC
  (his other agent sessions stopped):

  | Set | 8 workers | 18 workers | 24 workers |
  |---|---|---|---|
  | Owner's 1,289 EBSR002 scans (template `ebsr0021273`), reading | 6,544 to 6,538 (-0.10%) | 9,660 to 9,608 (-0.54%) | 9,986 to 9,999 (+0.13%) |
  | 400 Olympiad sheets (`inputs/` samples), reading | 5,095 to 5,127 (+0.63%) | 6,792 to 6,777 (-0.23%) | 6,709 to 6,698 (-0.16%) |

  Whole command within -0.52% to +0.31%. Answers identical: 0 differing CSV cells (1,290 and 401 rows), 0 differing
  sheet records, Excel identical except Run info "Started" and "Processing speed". The scans folder was unchanged.
  Both versions ran below the 17 October rates (EBSR002 11,895 at 18 workers then); the cause is not these fixes
  (old and new equal) and was not investigated; the 17 October figures were a median of 6 rounds.
- E1 on real large pages: `samples/sample6` (2,480 x 3,508) and `samples/community/UmarFarootAPS` (2,550 x 3,300),
  old against new: 0 differences; none of these pages reaches the 32-bit limit, so the fix changes nothing today.
- Browser (headless Chromium, the built UI served by the agent on port 5780, synthetic Guide demo): a double click on
  Start processing started one run; a failed open showed "Could not open the folder"; J did nothing behind an open
  menu and moved after it closed; a section card showed "1 multiple"; every new Guide passage rendered at desktop and
  390 px width. Light, dark and phone screenshots checked by eye.
- `tsc` clean; the Guide check reports 16 chapters, 636 ids, 72 screenshots, no problems; `web/dist` equals `docs`
  (91 files plus `contact_info_extraction_plan.md`). The changed launcher compiles with `cl /W4 /WX` (object only).
- Screenshots: none affected (the student dialog shot's student has no multiple or invalid answers; checked in the
  regenerated demo).

Mac impact: [[mac_updates]] CHG-20261025-01.
