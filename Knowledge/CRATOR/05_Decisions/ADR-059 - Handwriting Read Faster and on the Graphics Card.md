---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-23
tags: [crator, decision/adr, handwriting, offline-reader, performance, directml, silverzone]
---

# ADR-059: Offline handwriting faster on the processor with every reading unchanged, and on the graphics card checked against the processor

- Status: built and tested in source on 14 November 2026 (branch `wp-d`). Step 1 (the processor) and step 2 (the
  graphics card) are separate commits; each ships without the other. The owner's `omr` environment and the build
  lock are NOT changed here: step 2 reads on the card only where onnxruntime has DirectML (see **Packaging**).
- Builds on ADR-023 (offline-first handwriting), ADR-049 (a box for each value) and ADR-055 (printed details).

## Context

The owner, 14 November 2026: "Now that the local handwriting model has lot of work to do, its very slow, we need to
make it much much faster ... Currently measured speed is 12 hours for one lakh seven thousand sheets with the omr
process speed, while simultaneously compressing images is one hour. One possible solution is we run this on the
GPU, if the computer supports it". That run was on an office PC with an NVIDIA card, installed 2.3.3; this PC
(i7-14700K, 28 logical processors, RTX 4060 8 GB) is the test machine.

Measured on 448 of his sheets with **Final_Template** (14 values, 13.7 text lines a sheet): 349 ms of one core a
sheet, of which the recogniser (PP-OCRv6 small, onnxruntime CPU) 293 ms; on this PC today's code reads 18-21 sheets
a second with 16 reader processes (1,07,000 sheets in about 1.5 hours, not 12). 12 hours is 2.48 sheets a second,
less than one reader process of this CPU: `agent/cpu_budget.py` with `app.py` give the reader 1 process during the
bubbles and 2 after on a 6-processor PC (2 and 3 on 8). Emulated here (the reading pinned to 6 logical processors):
2 readers 5.8 sheets/s, 5 readers 9.2.

## Decisions

### Step 1: the processor, launch's readings, less work

1. **One ink analysis per box** (`handwriting_local._analyse`): the blank, dash and cross-out tests share it (each
   made it again: 11 ms a sheet).
2. **Printed details are read for their text only** (`LocalTextReader.read(quiet=...)`, the zone's printed values):
   their unclear and crossed-out flags were dropped by `handwriting.py` anyway, so their cross-out and empty-box tests
   are skipped. Their text, dash test and everything of every other value are unchanged.
3. **The printed check's template part once per zone** (`printed_check.template_part`, cached by `PrintedCheck`):
   the template picture's print, blank paper and letter heights, the same for every sheet (23.0 -> 12.6 ms a sheet).
4. **The handwriting process runs OpenCV on one thread** (`cv2.setNumThreads(1)`; with 28 threads its many small
   calls cost about a core: 247% CPU against 143% at the same speed).
5. **The checkpoint is fsynced once for many rows** (`hw_runloop.CheckpointWriter`): a row is written and flushed to
   Windows at once, fsynced within 0.5 s or 64 rows, and only then is the sheet reported as read
   (`CRATOR_CONTACT_PROGRESS`). Guarantee: **every sheet reported as read survives a crash of the program and a
   power cut**, as before (one fsync per sheet). A row written but not yet reported survives a crash of the program
   and may be lost in a power cut; that sheet is read again on Continue.
6. **A bounded window of sheets** (`hw_runloop.completed_in_window`, four times the sheet threads) instead of a
   future for every sheet of the batch at once.
7. **The reader takes the processors the run leaves** (`cpu_budget.handwriting_processes_final`, `--hwProcessesFinal`,
   `--hwWaitFor`): as before it grows by the bubble workers' share once the bubbles are done; once the run's JPG
   copies are done too (the agent writes `jpg.done` in the handwriting stage when the compression job ends, however
   it ends), to every logical processor but two (Balanced, Custom) or one (Maximum), at most 16 (16 to 26 readers
   read no faster on the 28-processor test PC). On a small computer Balanced and Maximum give the same workers; the
   run is then taken as Balanced.

The reader was split into `analyse_crops` / `read_groups` / `assemble_rows` with the same arithmetic
(`read()` = analyse + `recognise_lines` + assemble; `ctc_decode` = `merge_groups` + `decode_merged`): the card reads
through these parts.

### Step 2: the graphics card (DirectML), every reading the processor's

8. **Where.** `src/generic/hw_card.py`, `src/generic/hw_adapters.py`; `LocalZoneReader` routes a sheet to the card
   while it works, its interface unchanged (`--hwDevice auto|off`; without the argument nothing changes).
9. **One card process** (a child of the handwriting process) holds the only DirectML session: two sessions in one
   process crashed the whole process (onnxruntime-directml 1.23.0, measured). The reader processes prepare each sheet
   (crops, the tests, the lines at the recogniser's height, production's batches of them) and do nothing else; a
   crash or hang of the card process cannot take the reading down.
10. **Batches across sheets at production's width.** Each line keeps the padded width `batch_plan` gives it on its own
   sheet (a line's result depends on it); lines of that width from any sheet go to the card together, at most 32 lines
   and 20,480 columns (more overflowed the 8 GB card into system memory, 50 times slower without an error). Batch
   sizes are 1, 2, 4, ... 32 (DirectML prepares each new shape once). A bucket that has waited 0.5 s goes as it is.
   The card returns only the 96 of 18,710 columns any charset reads.
11. **The near-tie guard (identity).** A line is taken from the card only when none of its decisions lies within
   `EPS` = 0.01 (0.016 since window 1, item 32): the two best groups of every frame (which character, or none) and every character's probability
   against the 0.90 "unclear" limit (`handwriting_local.near_decision`). Otherwise the line's own production batch is
   read again on the processor, exactly as production reads it, and that reading is used. A card whose probabilities
   differ from the processor's by less than EPS / 2 therefore decides exactly as the processor everywhere. Measured on
   the owner's four batches: the largest difference 4.9e-4 (against 5e-3). Counted honestly (review 2): 4.2-5.4% of
   the lines have a decision within EPS (`linesNear`); with the rest of their production batch, which is read again
   with them, 10.6-15.9% of the lines are read again on the processor (`linesReread`; the figures given before as "lines
   re-read" were these).
12. **Self-check and audit** (superseded by step 4, 27-29). The first 8 batches and every 50th after were also run on
   the processor inside the card process; a difference over EPS / 4 dropped the card.
13. **Never a lie.** ONNX Runtime's Python API silently retries on the processor when a provider fails, even while the
   session is created (seen in phase 1: a CUDA "GPU" result that was the processor's). The session's fallback is
   disabled and its real provider checked (`DmlExecutionProvider` first); otherwise the card is refused.
14. **The card, chosen deliberately** (`hw_adapters`, DXGI, the same order DirectML's `device_id` uses): of the
   hardware adapters of NVIDIA, AMD or Intel, a card with at least 2 GiB of its own memory, the one with the most
   (the reading's session uses ~1.3 GiB of the card's memory at its largest batches, measured; it was 1 GiB before
   review 2); else the best of the others (graphics built into the processor, or a card with less memory), which is
   tried and kept only while the floor (30) says it is clearly faster than the processor. Left out: software adapters
   (the Basic Render Driver, which is also all that a remote desktop session or a card without its driver shows: "no
   graphics card this reader can use was found") and adapters of no graphics maker. On this PC DXGI lists the RTX
   4060 three times (two virtual displays draw with it); DirectML runs on all three at the same speed, and the first is
   taken.
15. **Watchdog.** A batch not answered in 20 s (120 s for a new shape: the time from sending a batch to the card's
   answer, not the processor's check of it), a batch shape three times running 15 times slower than its best
   (spilling into system memory; counted per shape since review 2), or a card below the floor (30) is dropped like a
   failed card.
16. **Fallback.** Any failure (an error from the card or its driver, the card process dying or hanging, a fault in
   this code's own threads) ends the card process; every sheet not yet answered is read again on the processor from
   the lines the coordinator still holds, and the rest of the reading uses the processor. No sheet is lost, no
   reading changes.
17. **One reading per card**: a named lock (`Local\CRATOR-handwriting-card-<LUID>`, released when the process ends);
   a second reading at the same time reads on the processor and says so.
18. **Plain onnxruntime** (no DirectML provider): the processor, no error and nothing that looks like a fault.
19. **Small readings** (under 300 sheets since review 2; 40 before) read on the processor, and say so: "Reading
   handwriting on the processor (150 sheets: the graphics card pays off from about 300 sheets)". With every batch shape
   checked before its first use, the card's start and those checks cost more than the card saves on a few hundred
   sheets. Measured (wall time of the whole reading, the card against the processor): with 4 reader processes 75 sheets
   9.9 s against 8.1 s, 150 sheets 13.3 s both, 300 sheets 21.1 s against 29.0 s, 600 sheets 33.8 s against 52.5 s;
   with 2 reader processes 75 sheets 12.5 s against 13.7 s, 300 sheets 27.7 s against 51.0 s. A re-read of a few sheets
   from Results and the drawer's Test (which never asks for the card) never wait for it.
20. **What the user sees.** Settings > Processing defaults: **Read handwriting on the graphics card**: **Automatic**
   (default) / **Off**; it is sent with every run and with Results' **Read handwriting**. Under the Process screen's
   handwriting bar, the reader's latest `CRATOR_HW_DEVICE` line: "Reading handwriting on the graphics card (NVIDIA
   GeForce RTX 4060)", "Reading handwriting on the processor", "... (turned off in Settings)", "... (the graphics card
   is in use by another reading)", "... (no graphics card this reader can use was found)", "... (the graphics card
   could not be used)", "... (the graphics card reader did not start)", "The graphics card stopped (the graphics card
   stopped answering); reading continues on the processor", "The graphics card gave a wrong answer (...); what it read
   is read again on the processor, and reading continues on the processor". The card's own error text never reaches
   the screen; it is kept in `run.json`.
21. **Recorded.** `handwriting.device.json` beside the readings, and `run.json` `handwriting.device` (this reading)
   and `handwriting.devices` (every reading of the batch: the run's, each re-read from Results, oldest first, each with
   `reading` and `when`; kept in `.crator/handwriting.devices.jsonl`, so a run read on the card and finished by a small
   reading on the processor says both): `used`, `name`, `reason`, `detail`, `lines`, `linesNear`, `linesReread`,
   `sheetsReread`, `sheetsRevoked`, `sheetsProcessor`, `besideMost`, `largestDrift`, `audits`, `shapes`,
   `auditSeconds`, `dropped`, `wrong`, `cardSeconds`, `output`, `outputReason`. The file is saved every 5 s while the
   reading runs (a reading stopped part-way leaves its counts) and removed at the start of a reading (an earlier one's
   is not taken for it); Results' **Read handwriting** writes it into `run.json` too (`hw_card.record_device`).

### Step 3: the card at its speed, the hybrid, flat memory (after the first measurements)

The first build read 22.7-23.6 sheets/s on this PC against 38 in the phase 1 prototype. Accounted on EBDL002 (1,986
sheets, 16 readers, the card process timed batch by batch; one change at a time):

| Change | Sheets/s | The card process's time (of its span) |
|---|---|---|
| The first build | 22.4 | model 63.9 s, its own audits 18.7 s, the rest 3.6 s (86.2 s) |
| No audits | 28.9 | model 62.9 s (66.5 s) |
| Guard at EPS 0.005 instead of 0.01 (7% re-read instead of 12%) | 22.6 | unchanged: the re-reads are the reader processes' work, and 16 were enough |
| Four batches in flight instead of two | 22.6 | unchanged alone |
| Exact batch rows instead of 1, 2, 4 ... 32 (4% padding rows) | 23.1 | model 61.6 s |
| Lines may wait 2 s instead of 0.5 s for their batch | 23.1 | batches were already 74% full (25.3 lines) |
| Only the 96 columns come back | 30.1 | model 40.5 s |
| Columns, no audits, four in flight | 43.5 | model 39.9 s (43.7 s): 671 lines/s, the prototype's 633 |

The coordinator was never the limit (its answering 3.9-5.4 s of the run); the card process never waited for work
(1.3-1.8 s). The two causes were the whole output coming back and the audits run in the card's own loop.

22. **Only the reader's columns come back** (`hw_columns.py`): the card reads the shipped model with one `Gather` of
   the 96 columns appended in memory as a second output (protobuf fields appended to the decrypted bytes; no second
   file, no `onnx` package); the processor reads the file as shipped. The first 8 batches (real lines) are also read
   for the full output on the card and the columns must be bit for bit its columns; otherwise, or when the card does
   not take the added node, the card reads the full output (record `output: full` and why), and when it cannot read at
   all the processor reads. `src/generic/models/MODELS.md` says what is done and why.
23. **The card process keeps the card busy**: one thread receives and builds the next batches, one runs the card,
   four batches in flight; the process runs above normal priority (it needs at most a core). (Its processor audits
   moved out of it in step 4: 28.)
24. **The hybrid**: while the card is the limit (all its batches taken and 256 more lines waiting), the next sheet is
   read whole by a free reader process, exactly as without the card (identity by construction); a quarter of the
   readers stay free for the card's preparation and re-reads. It is paced by the card's own speed: one more sheet
   beside the card while each batch shape keeps its quiet time (median within 10%), half as many when it is 20%
   slower. Measured on 4,713 sheets (step 3, before the probe): 12 readers always beside the card read 1,166-1,243
   sheets but slowed the card from 1.50 to 2.0 ms a line; paced, the run was about 3% faster than the card alone. (The
   rates of the time are left out: the clean figures of the final code are under Measurements.)
25. **The slow-card watchdog per batch shape**: a batch is compared with the same shape's best and never counted when
   under 0.5 s (a reading was dropped by the first rule, which compared small batches with large ones).
26. **Flat memory**: the reader no longer keeps every row; `handwriting.jsonl` is written at the end from this
   reading's rows in the checkpoint, in the sheets' order, byte for byte what the held rows gave (`write_in_order`).
   The finish step (WP-A, ADR-056) copies that file as before.

### Step 4: a card that gives wrong answers (review 2, 14 November)

An independent review attacked step 3 with fake cards. For a healthy card (this RTX 4060) the readings held. For the
card the guard and the audits exist for, they did not: NaN in the card's answer passed the guard (`NaN < eps` is
False), the unclear flag and the audit (`max(drift, nan)` keeps the old drift), so 3 of 24 values changed, none
flagged; audits sampled batches, not batch shapes (on EBSR002 135 of 146 shapes were never audited, 28.1% of the
lines), and what a card read before an audit tripped was kept (23 values on 15 sheets stayed changed); a card spilling
on some shapes only was never dropped. All reproduced as tests first, then:

27. **Every answer is checked as it comes** (`hw_card.answer_problem`): the batch asked for (an unknown or repeated
   batch id is wrong), the shape (lines x frames x 96, frames = padded width / 8) and type (float32), numbers only,
   every probability in 0..1, every frame's probabilities over all 18,710 classes summing to 1 within 1e-3 (the
   model's third output, `ReduceSum` of its softmax, added in memory like the columns; measured 3e-7 on the card, 3e-5
   on the processor), the reader's columns not more than that whole. Anything else is a **wrong answer**, at once, for
   every batch. Every comparison that guards a decision is written so that a value that is not a number fails safe
   (`near_decision`, the check's drift, the pace).
28. **Checks against the processor, out of the card process and unseen by it** (`hw_card.audit_in_worker` in a reader
   process: the official model, the very same input batch): the card is no longer told which batches are checked; the
   coordinator decides after the card has answered. **The first batch of every batch shape (rows x padded width) is
   checked before any batch of that shape is used**: DirectML prepares and runs each shape with its own kernels, so a
   card's arithmetic can differ by shape, and later batches of the same shape run the same kernels. Batches of a shape
   whose first check is under way wait for it. Then **one batch in 20 at random** (`AUDIT_RATE` = 0.05), held until its
   check passes. A difference over `AUDIT_LIMIT` (EPS / 4 = 0.0025 until window 1, 0.005 since: item 32; or not a
   number) is a wrong answer. The card's own time no longer includes
   any processor work, so a slow processor's checks are not the card's silence (F5); a check not back in 300 s drops
   the card (its sheets are read on the processor).
29. **A wrong answer revokes what the card read unchecked** (`hw_runloop.Revocation`): the card is dropped; every
   sheet still waiting is read on the processor; every finished sheet with a value from a batch not itself checked is
   read again on the processor and its row replaced. The rows already written are revoked in the checkpoint at once (a
   fsynced line `{"crator": "revoked", "keys": [...]}`); the continue (`load_checkpoint`), the finish's partial keep
   (`keep_partial_results`) and `write_in_order` drop a revoked row unless a later row for that sheet comes, so the
   processor's row is the one that counts, also after a crash and a continue. Such a sheet is counted as read once.
   Two windows closed after a test failed once on the merged branch under load (14 November): (a) a sheet whose last
   value had come from the card, finished at the moment another thread dropped the card, was handed over with the
   card's values marked as checked (the drop had sent it to the processor whole; the finish did not wait for that):
   a sheet with re-reads under way now waits for them (`CardReader._finish`); (b) a check under way when the card was
   dropped for another reason was ignored; it now still counts: if it finds the card wrong, what the card read
   unchecked is read again, and the reading waits for such checks (up to 300 s from their start) when it closes the
   card, before it takes the sheets to read again. (The failure itself was not a fault: on a busy machine the shapes'
   first checks were not back when the card was caught, so it had read nothing unchecked: sheetsRevoked 0, rightly.)
30. **The floor** (F3; replaced by item 33 in the last window): over every 30 s of reading (after the first 60 s) the
   card had to read a batch's columns at least 1.25 times as fast as all the reader processes would (their seconds a
   column, measured by the checks). It judged the card alone against an estimate of the processor that was not the
   run: 16 readers at the speed of one check made while the others idled overstated the processor 1.35 to 2.1 times,
   and the readers' other work (preparing every sheet, the guard's re-reads, the checks, sheets beside the card) was
   left out. In the last window's runs it sat at the line for a card that made the run about 1.5 times faster and
   dropped one that made it faster (printed values read once, the card short of work); the probe (item 33) replaced it.
31. **The JPG marker** (F4): when the run's JPG copies cannot be made, the marker that lets the reader take their
   processors is written once the readers' folder is made (it was written before the folder was made anew, and lost:
   the reader waited to the end). Finished and failed copies wrote it already (the job writes it however it ends).
32. **The guard and the limit move together (window 1, 14 November): `EPS` 0.016 (was 0.01), `AUDIT_LIMIT` 0.005
   (was EPS / 4 = 0.0025), `WATCH_DRIFT` 0.0025.** The argument:
   - *Checked against unchecked.* The checks bound the drift of the CHECKED lines only. The unchecked lines are about 20
     times as many, and the largest of a sample grows with its size: by the fit below, the largest unchecked drift lies
     about 2.9e-4 x ln 20 = 8.7e-4 ABOVE the largest checked one. That is an additive gap, not a factor.
   - *The two numbers and what each protects.* A decision (not near) can change only at a drift of EPS / 2: the guard
     must cover what the limit lets through plus the gap (at EPS 0.01 and a limit of 0.0045 the room above the limit
     would have been 5e-4, less than the gap). The limit protects the card from a false "wrong": 0.005 is twice the
     largest checked drift projected for 15 lakh sheets (2.5e-3); at 0.0025 a healthy card would have been dropped
     about once in fifteen 1-lakh readings (about 6,200 checks a reading against about 93,000 for one expected
     crossing). EPS protects the decisions: see the card k times worse below.
   - *The fit and its data* (`drift_study.py` in WP-D's scratch). Each reading's largest drift against its number of
     checks, 73 readings of 14 November including both 1-lakh soaks (951 checks: 1.03e-3; 1,189: 1.20e-3): random
     checks only (before step 4, 51 readings) largest ~ -3.3e-4 + 2.1e-4 ln(checks); every shape's first batch checked
     as well (22 readings) largest ~ -7.6e-4 + 2.9e-4 ln(checks), 2.5e-3 at 93,000 checks. Per line (6,152 lines of
     448 sheets, phase 1): median 1.4e-6, p99 7.0e-5, p99.9 2.7e-4, largest 7.0e-4; CUDA the same size (5.5e-4); the
     processor against itself (onnxruntime 1.23.0 and 1.23.2) exactly 0. The comparison is like for like: both sides
     get the same tensor from `build_batch` (rows, padded width, zeros); the card's columns are a bit-exact Gather of
     its full output (self-check); the processor's side is the official model. The higher largest drift of window 1
     (1.48e-3 against 6.2e-4 that morning) came from more and other batches being checked, not from load: the same
     values recur exactly in readings under different loads (8.11e-4 four times, 6.28e-4 three, 1.48e-3 three, one of
     them before step 4 at 21 checks): a reading's first batches are composed the same way each time.
   - *Measured on one card* (NVIDIA GeForce RTX 4060, DirectML 1.15.4 in onnxruntime-directml 1.23.0). For a card whose
     drift is k times this one's, both the checked maximum and the gap grow k times. Two measured inputs: the largest
     checked drift seen in a reading, 1.48e-3, and the gap, 8.7e-4. The limit keeps such a card up to k = 5e-3 / 1.48e-3
     = 3.4; its largest unchecked drift is then 3.4 x (1.48e-3 + 8.7e-4) = 7.9e-3, under EPS / 2 = 8e-3. So every
     decision stays the processor's for every card the limit keeps. The margin there is thin by construction (EPS was
     chosen for it): beyond it the limit drops the card. (At EPS 0.013, the first choice, every decision was covered
     only up to k = 2.8 while the limit kept the card up to 3.4: a band where neither held; closed with 0.016.)
     Every reading of a card drifting more than this one shows checks over the watch level (from k = 1.7), in run.json
     (`auditsOverWatch`) and in the log ("Handwriting checks against the processor: N checks, largest difference D
     (wrong over 0.005), M over the watch level 0.0025"). The test
     `test_the_guard_covers_what_the_limit_lets_through_plus_the_gap_to_the_unchecked_lines` pins this arithmetic.
   - *The price.* Lines read again: 12.9% at EPS 0.01, ~18% at 0.016 (the processor's merged values of the 6,152
     lines); measured in the last window on this PC and on the emulated 6 processors (more than about 5% of the sheets
     a second anywhere goes back to the coordinator before the soak).
33. **Faster with the card, or dropped: measured in the run (the last window, 15 November).** `hw_card.SpeedProbe`,
   asked by `LocalZoneReader.route` for every sheet it hands out while the card reads (before the sheet is planned,
   item 35). After `PROBE_WARMUP` (60 s from
   the card's start), every new sheet is read by the reader processes alone, as if the card were off (the card keeps its
   process and finishes what it holds; nothing on screen changes), for a settle (the sheets in flight turn over: 1.5 x
   in flight / the rate, at least 3 s) and a measurement (200 sheets at the card's rate, 8 to 40 s): a probe reads at
   the processor's speed, so it is as short as that allows. Sheets finished a second over the measurement against the
   minute before the probe, with the card (its first 30 s and the settle after a probe left out). Slower with the card by more than `PROBE_MARGIN`
   (5%) in two probes in a row: dropped, "this run was slower with the card than without it", the two rates in the
   record's detail (with values read once, the stretch's rate times `READ_ONCE_GAIN`: item 35). After a failed probe the next follows in `PROBE_CONFIRM` (50 s), so a card that slows the run is
   gone about 2.5 minutes after its start; after a passed one in 5 minutes, 15 once the card is 1.3 times faster or more.
   No verdict under 50 sheets in a window, nor with fewer than twice the sheets in flight left. Every probe is in the
   record (`probes`: when, sheets a second with and without the card, sheets in each window, verdict); the sheets read
   in probes are counted (`sheetsProbe`), as are the whole sheets read on the processor for a printed value's audit
   (`sheetsAudit`). The checks do not depend on it: a probe only sends sheets to the processor, whose readings are the
   processor's; every batch the card does read is validated and checked as before (shown by
   `test_the_probe_changes_no_check`). A card merely waiting for work gives the same rate with and without it and is
   kept. Its price: a probe of T seconds costs T x (1 - without / with); measured on 4,713-sheet runs 0.6-3.2% of the
   run, on 1,000-sheet runs on 4 processors 6-11% (the probe is a larger share of a short run), and over a long run
   0.3-1.5% (one probe every 5 or 15 minutes). In the clean runs of the final code every probe found the run faster
   with the card (this PC 47-49 against 25-30, six 28.5-29.6 against 13.8, four 14-15 against 8.0-8.4 sheets a second,
   before the factor of item 35).
   **What the probe cannot see.** It compares two stretches of the same run, a minute apart: whatever changes between
   them changes the comparison (another program starting, the bubble reading ending and the readers growing, the
   printed values' prints being learned early in a batch, a folder of different sheets). Two probes in a row and a 5%
   margin keep a single disturbance from dropping a card, not a lasting one that coincides with the probes. It measures
   the reader processes alone only for 8 to 40 s: work that piles up behind the processor more slowly than that (memory, the
   PC's heat) is not seen. It cannot see a card that would have been faster later (a reading that starts with sheets
   the card is poor at); a dropped card is not tried again in that reading. In the last 2 x in-flight sheets of a
   reading nothing is decided, so a card that slows only the end of a reading stays to the end. A weak card
   (graphics built into the processor, a card with little memory; `hw_adapters.choose` tries them when there is no
   card with 2 GiB of its own) is the limit while it reads, and the hybrid then reads whole sheets beside it on the
   processor: that narrows the gap the probe sees, so such a card can come out "as fast" (within 5%) and be kept.
   Graphics built into the processor share its power and heat budget: what the card takes from the reader processes
   is in the comparison as a net effect, nothing more is known of it. A card found slower is dropped about 2.5 to 3
   minutes after its start and the rest of the reading is a processor run in every respect (item 35).
   **In a run fed by the bubble reading (the 1-lakh run's finding, 15 November).** A real run's handwriting is fed by
   the bubble reading and starts slowly; every timing run before it had every sheet staged. In the 1-lakh run on the
   final tip the first probe started 60 s after the card started, before any sheet had come back: its settle, 1.5 x in
   flight / max(rate, 0.1), came to 1,200 s, so the stretch lasted 1,240 s: 13,234 of 13,314 sheets read on the
   processor at 15.5 minutes, the card idle (0-3% of the GPU), handwriting 13-16 sheets a second where the card reads
   about 31 while the bubbles run; then "no verdict" (no sheet in its window with the card). No reading changed (a
   stretch reads on the processor); the time was lost. **The lesson: a timing or probe claim is made only from a run fed
   as the owner's runs are fed, beside the staged ones.** The rules since:
   - The card's steady reading begins `CARD_WARM` (30 s) after its first sheet comes back; the first probe is due
     `PROBE_WARMUP` (60 s) into it. A due probe starts only when its "with" window (the last `PROBE_ON` s, never earlier
     than the steady start or the last probe's settle) holds `PROBE_MIN_SHEETS` (50) sheets finished and the reading was
     not waiting for its feed; otherwise it is asked again `PROBE_RETRY` (10 s) later. The window is a recent one that
     never reaches back into the start's dead time, so its rate is the card's steady rate.
   - The settle is capped at `PROBE_SETTLE_MAX` (60 s): settle + measure at most 100 s, whatever the rates. A stretch
     that cannot measure (too few sheets arrive, the run ends) ends inside that bound with "no verdict"; the next sheet
     goes to the card. "No verdict" is never a failure.
   - A reading starved by its feed (the handwriting has caught up with the bubbles) shows in both windows only how fast
     sheets arrive: with values read once the stretch counts x 1.13, so a card as fast as the feed would read as
     "slower" twice and be dropped for the rest of the run. A sheet that had to wait for its straightening (more than
     `FEED_WAIT`, 20 ms, in `StagedMatrices.take`) is handed out as having waited; a probe whose window with the card
     or whose stretch had more than `STARVED_SHARE` (10%) of such sheets cannot find the card slower ("no verdict: the
     reading waited for the bubble reading"); a due probe does not start while the reading waits.
   - Each probe's record says why it started then (the schedule, and how long it waited for a steady, fed window), its
     window with the card, settle, measure, stretch, the share of sheets that waited in each window, and the verdict.
   - **Proven in fed runs** (15 November, the final tip 922d185 through a private agent, fed by the bubble reading, the
     template as it will be, JPG copies on, Balanced, the card Automatic, the owner's environment; sheets hard-linked
     from the owner's batches):

     | run | sheets | read by the card | probes (stretch) | result files |
     |---|---|---|---|---|
     | before the fix: the 1-lakh run (779d8ba) | 1,09,080 | 28% (72% in probe stretches on the processor) | 1,240 s and 1,150 s, both "no verdict"; a third ran to the end | 65.2 min |
     | (a) this PC | 40,905 | 89.1% (0.6% in the stretch, 10.3% beside the card) | one, 11.5 s, faster | 16.8 min |
     | (d) this PC | 59,994 | 88.7% (1.0% in stretches, 10.3% beside) | two, 11.6 s and 11.0 s, faster | 24.5 min |
     | (b) this PC, one ordinary batch | 2,727 | 91.7% | none (the handwriting ended before the first was due) | 1.35 min |
     | (c) 4 processors emulated, card on / off | 2,000 | 87.1% | one, 38.3 s, "as fast" (kept) | 217 s / 267 s |

     (d)'s second probe, the one that made the loop: due 15 min after the first (the card found 1.3 times faster or
     more), its window with the card the 60 s before it (in the past, no dead time), 3,073 sheets, 51.22 a second
     against 28.75 x 1.13 = 32.5 on the processor; settle 3.0 s, measure 8.0 s. (d)'s handwriting read 29-41 sheets a
     second while the bubbles ran and 48-53 after them; its bubbles were done at 10.5 min, the handwriting 13.0 min
     later. (b)'s readings are those of block C's card run of the same batch on every one of its 2,727 sheets (the six
     lines in `handwriting.work` change no reading). (c)'s probe: 7.82 a second with the card against 6.96 x 1.13 =
     7.86 without, while the bubbles ran. The 1-lakh run with the probe as fixed: about 44-45 min to the result files
     at (d)'s rates (an estimate, not measured).
   - Next steps, not done (WP-F's review of the fix): the device record does not say why a run had no probe (a run fed
     more slowly than the card reads keeps the card unjudged, which is right, but it should be said); the measure is
     sized by the card's rate, so with a strong card and a very weak processor the processor can finish fewer than 50
     sheets in it and every probe gives no verdict (about 4% of the cases WP-F worked through), the card then kept
     unjudged.
34. **Sheet threads with printed values read once** (the last window): a sheet spends longer in its thread before a
   reader process takes it (the printed-details check, each box compared with the prints), so with any value set "read
   it once" the reading keeps `READ_ONCE_THREADS_PER_READER` (2) threads a reader process + 2 (at most 64), with the card
   or without it; with the card at least 64 + readers as before (`handwriting.run_handwriting_extraction`). Measured on
   this PC, 16 readers, the template as it will be, on the processor: 18 threads 22.7 sheets a second, 32 threads 31.2
   (WP-F's driver, 9d60d16); the final code with the rule's 34 threads and WP-F's cheaper comparisons: 33.2-33.35 (clean).
35. **Printed values read once only where the card is not in use (rule R, task master, 15 November; as ruled again,
   R2, the same evening).** Measured (block A, 15 November; code cdf0c7d; the template as it will be against the same
   template with "read it once" unticked; with a driver that carried a sampler, so only as ratios within one limit; the
   clean rates are under Measurements): on the processor alone the layer (ADR-061) gains 23-26% on 4, 6 and 8 logical
   processors and 4% on this PC (its comparisons in the coordinator were the limit; with WP-F's cheaper comparisons
   about 15%: 33.3 clean against about 28.8); with the card it never pays: a wash on four, -14% on six, -12% on eight,
   -24% on this PC. Its audits read whole sheets on the processor (17% of the
   sheets on six and this PC), what the card read unchecked teaches no print, and its comparisons move the limit to the
   coordinator. So: **one question per new sheet**, asked before the sheet is planned (`LocalZoneReader.route`; its
   answer goes with the sheet to `submit`, so a sheet's plan and its route never disagree): is the card in use?
   - *Yes*: the card reads it (`ON_CARD`), or a speed probe's stretch reads it on the processor (`ON_PROBE`): the
     sheet is planned **without** the layer: every value set "read it once" is read like any other value; nothing
     compared, audited, taught or given. A card run's readings are those of the same template with "read it once"
     unticked, on every sheet (the stretch's and the hybrid's "beside" sheets too).
   - *No*: no card in this reading, or the card was dropped (the probe, a failure, a kill, a wrong answer)
     (`ON_PROCESSOR`): planned **with** the layer exactly as a processor run plans it; the rest of the reading is a
     processor run in every respect, so a dropped card on a small PC does not lose the layer's 23-26%. A card found
     slower in two probes in a row is dropped and the rest of the reading is a processor run.
   - **The probe's verdict with values read once** (R2): the stretch is plain, but the processor run that would
     replace the card reads once, so the card's rate is compared with the stretch's times `READ_ONCE_GAIN` (1.13): a
     probe fails when with < 0.95 x 1.13 x without; two in a row drop the card as before; "1.3 times faster or more"
     (the 15-minute spacing) is taken against the corrected figure too; a reading without values read once: factor 1.0,
     as before. Each probe records with, without as measured, the factor and the verdict. Measured (15 November, clean,
     faf0cbe): the real processor run with the layer against the plain stretch, six 15.60 / 13.88 = 1.12, this PC
     33.3 / 29.5 = 1.13.
   - Why not the layer in the stretch (rule R's first form, replaced): a stretch with the layer showed none of its
     gain (six 13.75 with it against 13.88 plain; this PC 24.9-28.3 against 29.5): one cold stretch of about 200 sheets,
     66-80 sheet threads deciding at once, learns almost nothing in time. It made the "without" figure noisier (the real
     run against the stretch from 1.13 to 1.34) and the files of a card run differ on the stretch's sheets. A plain
     stretch is a steady estimator.
   - **Stated limits.** 1.13 is measured on two PC sizes and three batches; what the layer gives depends on how much of
     a batch is printed the same, so a card within about 5% either side of the corrected figure can be kept or dropped
     wrongly by about that much. The plain stretch reads higher than a whole processor run on small PCs (six 13.88
     against about 12 for the same template unticked over a whole run): the stretch's sheets were made ready ahead
     (aligned, cut, the printed-details check done) by the many sheet threads of a card run (64 + readers), so in the
     stretch the readers only read; the factor is measured against the stretch, so it carries that. A batch whose
     ticked values never repeat (every print different, or every sheet written on) gets nothing from the layer, so the
     factor over-credits the processor there and a card up to about 7% faster than the plain processor could be dropped
     wrongly. After a drop the layer starts cold under the card run's 64 + readers sheet threads: about 46 more sheets
     read in full on this PC and about 58 on six, once per drop (WP-F's review). On 4 processors, while the bubbles
     run, the probe's corrected figure sits right at the card's rate (proving run (c): 7.82 against 7.86, inside the 5%
     band), though over the whole run the card made it 19% shorter (217 s against 267 s): the card's lead grows once
     the bubbles end. With a stretch's noise of about +-4% a probe there (true ratio about 1.0) reads "slower" (under
     0.95) about one time in eight; a drop needs two in a row, about 2% for each probe that fails first. A batch of a
     few thousand sheets meets one or two probes while its bubbles run; a lakh on 4 processors (one OMR worker, the
     bubbles about 100 minutes) meets about twenty at five-minute spacing, so the chance of a drop adds up to roughly a
     quarter there, and the drop costs the handwriting's tail its 19%. Next step, not done: no "slower" verdict from a
     window in which the bubbles were still being read, or a second look once they end.
   - Sheets in flight at a drop (planned without the layer) are read whole and plain on the processor as before; a sheet
     routed to the card whose card is dropped before it is read goes to the processor whole and plain too.
   - Said where it is seen: the reuse record (`sheets`: planned with the layer, and without it with why, "the graphics
     card was in use"; a sheet read again after a wrong answer is planned, and counted, again), the
     device record (`readOnce`, `sheetsEveryValueRead`, each probe's `factor`) and the device line ("printed values are
     read on every sheet while the card is in use"). The thread rule (item 34) is unchanged.
   - Fail closed: a reader that has a card but cannot be asked where a sheet goes (no `route`; never the real reader)
     plans every sheet without the layer, as if the card read it.
   - Unreachable now, kept as the safety net (WP-F's review): a value the card gave unchecked reaching
     `PrintReuse.learned` (`learn(unchecked=True)`, `card_unchecked_crops`, the `notTaughtByCard` count): if the
     invariant ever broke, nothing card-read would teach and the record would show it. Still reached: revocation and the
     "again" pass after a wrong card answer, for the sheets the card read unchecked (all planned without the layer); the
     card is dropped by then, so they are read again on the processor with the layer, as a processor run reads them,
     each decided and taught once (WP-F's test, `test_a_wrong_card_s_sheets_are_decided_once_in_the_again_pass`).
   - Open, later: remove `submit(processor=True)` while the card reads and the `sheetsAudit` field, now always 0; the
     stale texts at print_reuse.py (module docstring on `card_unchecked_crops`, `SheetPlan.processor`'s), print_library.py
     (`learn`'s `unchecked` and its count) and the Guide's Settings page (web/src/guide/content/10-settings.md: a print
     learning only from readings made on the processor or checked against it); the Settings and Guide texts wait for
     the clean numbers (WP-F has drafted them).

### Step 5: Settings says which card, whether it reads, and why not (WP-H, 15 November)

36. **This computer's graphics card, and Check now** (`src/generic/hw_check.py`, `agent/graphics_card.py`,
   `web/src/components/GraphicsCard.tsx`, under the switch of item 20). The owner pointed at another project of his
   for the idea (a staged diagnosis, a short real test that proves the card works, a structured result, a refresh after
   a driver update, automatic fallback); its means (`nvidia-smi`, NVIDIA only) were not taken.
   - *The diagnosis* (`GET /api/graphics-card`, a fraction of a second, no card process, no console program): every
     adapter DXGI lists (`hw_adapters.list_adapters`) with its maker, its own memory and its driver's version and date
     (the registry's display class key, `HKLM\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-...}`, read with
     `winreg`, matched by maker id and name; for NVIDIA also NVIDIA's own number, 32.0.15.6094 = 560.94); which one
     Automatic uses (`hw_adapters.choose`, unchanged) and, for each other, why not (Windows' own display without a
     driver; a virtual or remote display; the same card listed again for a display it draws; less memory of its own;
     an equal card listed later); and whether this copy has the graphics-card part (`hw_card.provider_available`).
   - *Check now* (`POST /api/graphics-card/check`, a job, `agent/jobs.py`): the agent runs `main.py --hwCheck` (a
     worker, headless like every worker), which runs the run's own card path and nothing of its own:
     `hw_card.decide("auto", MIN_SHEETS)`, `hw_card.start_card` (the card process, its named lock, DirectML and not a
     fallback, the column output bit for bit the full output's on the first batches), `CardReader` with the run's
     reader-process functions (`prepare_in_worker`, `read_groups_in_worker`, `audit_in_worker`: every batch shape's
     first batch checked against the processor before use, every answer checked, the guard), in a pool of the reader
     processes a run uses here once its bubbles are read (`cpu_budget.handwriting_processes_final`: 16 on the test
     PC). Generated test sheets (12 values each, invented words drawn with OpenCV's script font, never a scan; 8 a
     reader process, 48 to 160) are read three times: on the card (it prepares its batch shapes), on the processor
     alone exactly as a run without the card reads them (`handwriting._local_read`), and on the card again. Every value
     of both card readings must be the processor's (text, unclear, blank, crossed out); otherwise "its readings of the
     test sheets were not the processor's". Speed: sheets finished a second from the 20th to the 90th percent of the
     sheets of a reading (its start and its end left out), card against processor. The card process and the reader
     processes are ended however the check ends (`CardReader.close`, the pool shut down, each in a thread with a time
     limit); each reading has 120 s, the card's start its own 180 s (`START_TIMEOUT`); the agent ends the worker's
     whole tree after `JOB_TIMEOUT` (10 min) or when the job is stopped.
   - *Never beside a reading*: refused while a run of this agent is active or a reading of handwriting from Results
     runs ("CRATOR is reading sheets on this computer: check the graphics card after that reading ends."); the card's
     named lock is honoured as in a run (another reading on the card: "in use by another reading"). The other way
     round, a run or a Results reading that starts stops a check first and waits for its processes to end (at most
     20 s, `stop_for_run`, one line each in `app.py`'s run start and `api.py`'s handwriting job): the check's card
     process holds the card's lock while it reads, and a run that found it held would read on the processor throughout.
     `start` asks whether CRATOR reads and registers its job under one lock, and `stop_for_run` lists and stops checks
     under the same lock (WP-A's review); a run is active (its entry "preparing") before it stops checks, so a check is
     either registered and stopped, or refused. *What counts as a reading*: a run of this agent from its entry
     ("starting", "preparing") until its readers and its finish have ended, and a Results job of kind "handwriting"
     (Read handwriting, Retry, Continue, Read with AI), whatever its size (one of fewer than 300 sheets reads on the
     processor, and is still refused beside, for the processor's sake). *What does not*: the drawer's Test on sample
     sheets (it never asks for the card), JPG copies still being made after a run's readers have ended, result files
     being written for a batch again, Evaluate, Results' lists being built, a Google batch being sent or fetched. They
     use the processor, not the card: a check beside them is right but its speed figure is lower.
   - *Said*: a status, one line, details and what to do, in the Guide's words (`hw_check.describe`): ready ("NVIDIA
     GeForce RTX 4060: CRATOR can read handwriting on it, about N times as fast as the processor on CRATOR's test
     sheets": what was measured, not corrected by `READ_ONCE_GAIN`; the Guide says that a template with printed values
     read once narrows the gap, about 13% where measured; task master, 15 November), about as
     fast, slower (a run switches it off; Off keeps it out), could not use it (the reason CRATOR got, the same words as
     the Process screen's line; update the driver from the maker's site, then Check now again), in use by another
     reading, not checked yet (a card of 2 GB or more; or graphics built into the processor / a smaller card, tried in
     each run and switched off when slower), no card CRATOR can use, the graphics-card part not installed in this copy.
     The last check's facts and time are kept in the agent's data folder (`graphics_card.json`) and shown while the
     card Automatic uses is the one checked. The driver's own words (`detail`) are kept there and in the agent's answer
     for support, never on screen (as item 20).
   - *What it does not do*: it does not change what a run does (Automatic chooses and drops a card as before; the
     panel only reports); its speed is of test sheets at that moment (other programs change it), not a promise for a
     run, which measures its own (item 33). It sees this agent's readings only: a reading of another CRATOR agent on
     the same computer on the processor is not seen (one on the card is: its lock).
   - *Decided not to build (task master, 15 November): trying the next card before the processor.* When the card
     Automatic chose is refused, the reading goes to the processor, as before; it does not try another adapter. What it
     would take: `hw_adapters` giving an ordered list (the same card's extra listings removed), `decide` / `start_card`
     trying the next one only on a quick refusal at the start ("could not be used", an error message; never on "in use"
     or a start that times out), at most once, and the record and the Process screen line naming both cards; changing
     cards in the middle of a reading (a wrong answer, a card that stopped answering or is slower) would need a new card
     reader, a new speed probe and revocation per card, in the module the identity of every reading rests on. Why not:
     the next adapter is nearly always graphics built into the processor, which the speed probe usually drops after
     about three minutes (probe time and ~1.3 GB of shared memory spent); a slow refusal would add up to
     `START_TIMEOUT` (180 s) per card tried before the first sheet is read; on laptops both share one driver stack, so
     one fault can take both. The panel shows a refused card and what to do (update the driver, Check now again), and
     the processor reads the reading meanwhile with every value its own.

**What is guaranteed, and what is not.** With the processor (Off, plain onnxruntime, a small reading, or a card that
was refused or dropped) every value is the processor's. With the card, every value is the processor's except in one
case: the card is wrong by more than 0.008 (EPS / 2, item 32; 5.4 times the largest difference measured on this card)
on a decision in batches that are never checked, every batch that is checked for the rest of that reading is right,
and every one of its answers is numbers that add up. A wrong answer anywhere in a reading takes back everything the card
read unchecked, whenever in the reading it came (also one found by a check that was under way when the card was
dropped for another reason). This cannot be closed further without reading every batch on the
processor, which is reading on the processor: whether the card read a batch right can only be known by reading it
again. What the checks bound: a card wrong on k unchecked batches of a reading (beyond each shape's first) goes
unnoticed with probability (1 - 0.05)^k: 0.6% at k = 100, under 1e-10 at k = 500, of the ~47,000 batches of a lakh. A
fault confined to fewer batches than that can pass. The rate is one number; its price is measured in the timings
(each check reads one batch on the processor: 0.43 s of one reader process on average here). With printed values read
once (ADR-061), a value given from a print is that print's reading, made only from readings on the processor (item 35:
the layer works only where the card is not in use); it is not that box's own reading, and such a box never reaches the
card or a check.

**For a layer before the model** (WP-F: identical printed text read once and reused). A sheet's lines are decided to
go to the model in one place per path: `hw_card.lines_for_the_model(prep)` on the card path (all lines today) and
`LocalTextReader.read` between `_analyse` and `recognise_lines` on the processor path (and the reader processes'
`read_groups` for the guard's re-reads). A layer that answers some lines itself must (1) put its answers into the
prepared sheet (`prep`) before the sheet reaches the card, as each line's `(text, probabilities)`, and have
`lines_for_the_model` leave those lines out (the card reader then takes them as given: they are neither checked nor
revoked; the layer answers for them); (2) leave `prep["groups"]` (production's batches by width) as production made
them, or prove the processor's own readings unchanged when it changes them (a line's result depends on its padded
width, and in the last digits on its batch mates); (3) know that fewer lines per sheet means fewer lines waiting for
the card: the card is the limit less often, so the hybrid's pace gives the processor more sheets (nothing to change),
and the floor compares columns per second (unchanged).

## Measurements

(All on this PC; the readings compared with ident_compare: every sheet's text, unclear and crossed flags, Correction
and error.)

**Acceptance, old (`launch`) against new, the owner's four batches** (MBDL001 2,727, EBDL002 1,986, EBDL004 2,425,
EBSR002 1,289 sheets = 8,427 sheets, 117,614 values, Final_Template, the reader straightening each sheet itself, 8
reader processes):

| New | Differences | handwriting.jsonl byte for byte |
|---|---|---|
| Step 1 | 0 | the same, all four |
| Step 2, card on | 0 | the same, all four (largest drift 4.9e-4; re-read 10.5-14.3% of lines) |
| Step 2, card off (Settings) | 0 | the same, all four |
| Step 2, card process killed from outside after 600-612 sheets | 0 | the same, all four (64 sheets in flight re-read on the processor each time) |
| Step 2, plain onnxruntime (no DirectML provider) | 0 | the same, all four ("processor", no reason shown) |
| Step 3 (the columns, the hybrid at full use), card on | 0 | the same, all four (391 / 255 / 362 / 92 sheets read beside the card) |
| Step 3 (the paced hybrid), card on | 0 | the same, all four |
| Step 3 merged on the integration line (wp-b d471ae7), card on | 0 | the same, all four (output "columns", largest drift 4.6e-4, 26-272 sheets beside the card) |
| Step 3 merged, card process killed from outside after 600-611 sheets | 0 | the same, all four |

Also: the whole app (agent and worker) under `onnxruntime-directml` in a private venv, a real run of 450 sheets
through the agent: the status said "Reading handwriting on the graphics card (NVIDIA GeForce RTX 4060)", `run.json`
recorded the card (6,152 lines, 791 re-read, largest drift 8.9e-4), and its CSV is byte for byte the CSV of the same
run under plain `onnxruntime` ("Reading handwriting on the processor", nothing in the agent's log that looks like a
fault). A card reading started while another held the card read on the processor ("the graphics card is in use by
another reading"), so with the processor's own readings.

**Speed, clean, the final code** (15 November, export of faf0cbe = rule R + WP-F's cheaper comparisons; the
template as it will be; the handwriting pass after the bubbles, every sheet's straightening staged, timed around the
whole pass with no sampler (WP-F's method, `w3c.py`); sheets a second, whole run / steady (first rows to the last);
4,713 sheets of the four batches on this PC and on 6 processors, the first 1,000 sheets of EBDL002 on 4 and 8; a
smaller PC emulated by pinning the whole reading to its processors, with the readers the app gives it):

| PC (readers) | with the card | on the processor | 2.3.3 (launch, the template of today, processor) |
|---|---|---|---|
| This PC, 28 processors (16) | 43.4-43.7 / **45.3** | 33.2-33.35 / **33.8-34.1** | 21.6 / **22.0** |
| 8 processors (6) | 26.8-26.9 / **29.0** | 20.8 / **21.5** | - |
| 6 processors (4) | 25.4 / **26.0** | 15.6 / **15.8** | 9.5 / **9.7** (1,000 sheets of one batch: approximate) |
| 4 processors (2) | 11.1-11.5 / **11.7** | 9.4 / **9.6** | - |

With the card the template as it will be reads as fast as the same template with "read it once" unticked (this PC
43.5 against 43.6, six 25.4 against 25.6: item 35). For a long run quote the steady rates. Every probe found the run
faster with the card; no card was dropped.

**The onnxruntime package** (15 November, card off, the processor only): onnxruntime-directml 1.23.0 against plain
onnxruntime 1.23.2 against plain 1.23.0 (the card's environment with only the package swapped): within 1% on this PC
(21.2-21.5 sheets a second each, today's template) and on 6 processors (9.33 against 9.35); the readings identical on
every sheet. A PC without a card loses nothing to the card's package.

**A lesson: a timing run carries no sampler.** The runs of the afternoon carried a stack sampler and a process scan in
the coordinator and a timing file written per sheet in every reader process. WP-F's own script on the same code and
processor speed read 31.05 sheets a second where they read 28.4: they cost about 9% where the coordinator is the limit
and about 5% elsewhere. Comparisons within one limit held; their rates are left out here. Where the limit sits is
measured on separate runs marked as such, never quoted as rates.

**E (one batch per box, the card's lines grouped by value), measured and parked** (branch wp-d-e): slower than the
whole-sheet path with the same driver (4 processors 9.4-9.6 against 10.7, 6 processors 19.6 against 20.3-20.5 sheets a
second); not taken.

**1 lakh soak, step 3 merged, as the owner runs it** (earlier code, before the probe and rule R; the 1-lakh run on the
final code replaces it) (a private agent of the integration line + this ADR, the
onnxruntime-directml venv; 1,09,080 hard-linked copies of the four batches in 40 bundle folders, a bundle batch,
JPG copies on, Balanced: 10 bubble workers, 7 readers then 16, the card on Automatic): JPG copies done at 16.2 min,
bubbles at 19.7, handwriting at 47.0 (27 min behind the bubbles), the run with its result files at 48.5. Handwriting
31.6 sheets/s while the bubbles and JPG copies ran, 44.3 after (first 10 min 29.0, middle 44.1, last 10 min 43.4).
1,171,535 lines on the card, 11.9% re-read by the guard, 23,518 sheets (21.6%) read beside the card, largest drift
1.03e-3 in 951 audits, the card never dropped (output "columns" throughout), its own time 2,520 s. Memory: the
coordinator 350-610 MB working set without a trend (it went up and down over the run; committed at most 1.4 GB); the
card process at most 814 MB working set and 3.2 GB committed; the card ~1.5 GB of its memory; 16 readers 4.3-4.7 GB.
40 sheets without alignment markers, no other error. "Stop handwriting only" on the same base: answered in 0.3 s, no
card process left, and `run.json` recorded the reading's counts at the stop (728 lines).

**1 lakh soak, first build** (bubbles and handwriting together as the agent runs them, 10 bubble workers, 7 readers then 16,
the card; 1,09,080 hard-linked copies of the four batches): bubbles done at 14.6 min, handwriting at 78.6 min (it
finished 64 min behind the bubbles). Handwriting 19.8 sheets/s while the bubbles ran, 24.1 after (first 10 min 19.1,
middle 24.3, last 10 min 23.2). 1,495,040 lines, 12.0% re-read by the guard, largest drift 1.2e-3 in 1,189 audits
(limit 2.5e-3), the card never dropped, its own time 3,714 s of 4,715. Card process: 1.4-2.0 GB working set, 4.0-4.3
GB committed, flat; card memory ~1.6 GB; coordinator threads (120) and handles (~1,020) flat. The coordinator's
working set rose from 350 to 550-720 MB: it keeps every row to write `handwriting.jsonl` in order at the end (as
before this ADR, ~5 KB a sheet); the queues are bounded. 40 sheets without alignment markers, no other error.

**Where the card's time goes** (measured, not built): the model's output is the softmax over all 18,710 classes;
the card sends all of it back (48-383 MB a batch of 32 lines) and the reader keeps 96 columns. The same model with
one Gather of those columns added as a second output (by appending to the model's bytes; no new package) gave the
same bits on the card and 1.6-2.0x less card time a batch (160 px: 22.8 -> 11.5 ms; 320: 62 -> 39; 640: 110 -> 63;
1280: 198 -> 105). By the model's work, the two long printed values (the school name's two lines and the subject
line) are 44% of every sheet's (448-sheet sample, padded width), on the card and on the processor alike.

## Alternatives rejected (phase 1, measured)

- **CUDA** (onnxruntime-gpu): 25% faster than DirectML on the RTX 4060 end to end (48.6 against 38.0 sheets/s in
  the prototype) for 2.3-2.7 GB more download, NVIDIA only, cuDNN version traps (9.28 failed, 9.10 works) and TF32
  on by default (3 values changed, 1 silently). **TensorRT** / TensorRT-RTX: similar size, RTX 30 and newer only,
  numerics unverified. **Windows ML**: needs the Windows App SDK runtime installed and Windows 11 24H2 for vendor
  providers. **fp16**: 13 values changed (4 silently). **int8**: 846 changed, and slower. **OpenVINO** on the
  processor: no faster (16 processes 365-382 against 432-438 lines/s). **A smaller model** (PP-OCRv6 tiny): handwritten
  English accuracy 39.3 against 61.1. **Two sessions on the card in one process**: crash.

## Packaging (for the integration step, with the owner's go)

- `build/nuitka/requirements-build.txt`: `onnxruntime==1.23.2` -> `onnxruntime-directml==1.23.0` (the last with a
  Python 3.10 wheel; `onnxruntime_directml-1.23.0-cp310-cp310-win_amd64.whl`, 25,113,303 bytes, SHA-256
  `184fb5255b544edc2a14e95051f91864ab4dd868425472b54c3f26d2c3b1f456`, 25 September 2025). Both provide the
  `onnxruntime` module: uninstall one before the other. Its CPU provider gave bit-identical outputs to 1.23.2 on all
  6,152 sample lines. The `omr` environment the same way.
- Nuitka: `onnxruntime/capi/DirectML.dll` (18,527,800 bytes, Microsoft-signed) does not match the `onnxruntime*` DLL
  rule (Release Build): include it explicitly and check it beside `onnxruntime.dll` in the build; size +~30 MB
  (`onnxruntime` 71 MB against 41 MB).
- Licences: the wheel is MIT; DirectML is under Microsoft's "MICROSOFT DIRECTX MACHINE LEARNING (DIRECTML)" terms
  (NuGet `Microsoft.AI.DirectML` 1.15.4): redistribution in an application for Windows allowed, not as a stand-alone
  offering, notices kept. `legal/third_party/` and `THIRD_PARTY_NOTICES.md` need the entry.
- Defender: a Microsoft-signed DLL; the frozen-launcher issue (memory note) is unrelated.
- DirectML is in "sustained engineering" (onnxruntime docs): supported, no new features; Windows ML includes it as
  "legacy". Every onnxruntime after 1.23 needs Python 3.11 or newer.
- **Done in 2.4.0** (16 November 2026, build `2.4.0-5894717-20261115T222334Z`). `crator_build` brought to the lock
  by `make_build_env.ps1 -Update` (onnxruntime 1.23.2 removed first, onnxruntime-directml 1.23.0 installed, its files
  the same as `omr`'s). Both binaries of the runtime delay-load `DirectML.dll` and load it from their own folder;
  `build/nuitka/crator.nuitka-package.config.yml` (`--user-package-configuration-file`, module `onnxruntime.capi`,
  checksum Nuitka's own) puts it at `onnxruntime/capi/DirectML.dll`. Nuitka's own dependency scan of
  `onnxruntime.dll` adds a second copy at the payload's root (`directml.dll`, the same bytes, unused, 18.5 MB):
  `check_payload` accepts only copies equal to the build environment's file and refuses a payload without the one
  beside the extension module; the packaged self-test `graphics_card_part` checks it as Settings finds it. Notices:
  `legal/third_party/onnxruntime-directml-1.23.0` (the wheel's MIT and third-party texts, and DirectML 1.15.4's
  `LICENSE.txt` and `ThirdPartyNotices.txt` from Microsoft's `Microsoft.AI.DirectML` 1.15.4 package, pinned in
  `tools/notices/sources.json`); `THIRD_PARTY_NOTICES.md` names them. Proof (pre-signing check): the package's card
  process mapped the package's own `onnxruntime/capi/DirectML.dll` (Windows' own `System32\DirectML.dll`, 1.15.6 on
  this PC, not); the card read MBDL001 in the package as in the source (29,237 lines, never dropped, largest
  difference 8.1e-4; every cell the same as the source's with the card); Settings' Check now: ready, 0 of 1,536 values
  different, card 129.9 test sheets a second against the processor's 35.2.

## Consequences and risks

- Can stopping the card hang the reading (WP-H's question, 15 November)? `ProcessLink.stop()` sends "stop" down the
  pipe; a send to a process that no longer reads waits while the pipe is full. It is called only by `CardReader.close()`
  and only for a card not dropped (after any drop `_fail()` kills the process: no send). At a reading's end every
  batch is answered, nothing unread is in the pipe and the dispatcher is not sending: the few bytes go at once, then a
  join of 5 s and a kill if still alive. "Stop handwriting only" ends the handwriting process tree (no `close()`). The
  one bounded case: `close()` reached with sheets still under way (an unexpected exception in the reading's loop) while
  the dispatcher sits in a blocked send to a card that stopped reading: `stop()` waits for the send lock until the
  watchdog, still running while sheets remain, drops the card (20 s, 120 s for a new shape) and kills it; so at most
  about 120 s, never for good. An option, not taken: about 5 lines in `stop()` (the send lock taken with a 5-s timeout;
  if not free or the send fails, kill at once) would make that worst case 5 s.
- The guard re-reads 10.6-15.9% of lines on the processor (4.2-5.4% near a decision, the rest their batch mates); with
  the checks (every shape's first batch, one batch in 20) and the preparation that is the processor's whole share.
- A different card or driver could differ more than this one: the answer checks and the checks against the processor
  drop it then, and what it read unchecked is read again on the processor. What remains is said under "What is
  guaranteed" (step 4): a card wrong only on batches never checked, while right on every one checked.
- `largestDrift` is from the checks (every shape's first batch, then one in 20), not every line (1.2e-3 at most in a
  lakh before review 2, limit 2.5e-3).
- The first batch of every shape waits for its check: a reading's first minute is slower (on 150 sheets with 4
  readers the card was no faster than the processor: 75 shapes checked, 32 s of the readers' time); over a lakh the
  shapes are a few hundred and the checks one batch in 20.
- The card is the limit (about 45 sheets/s steady with the RTX 4060 here, 26 on 6 processors): a slower card reads
  less, a faster one more; the processor's share stays the same.
- The card process: working set ~1.0 GB, committed ~3.3 GB (most of the committed bytes are reservations, not RAM in
  use); the card ~1.4 GB of its memory. Each reader process ~370 MB (unchanged by this ADR).
- The hybrid gains little on this PC (the readers beside the card take processor time the card process needs; paced,
  it stops before it slows the card); it may gain more where the card itself, not its process, is the limit.
- The column output is checked bit for bit on the first 8 batches of every reading, not on every batch (a card that
  changed its arithmetic later in a reading would still be caught by the answer checks, the checks against the
  processor and the guard).
- Graphics built into the processor is now tried when it is all there is; while it reads it uses ~1.3 GB of the
  computer's memory, and it is dropped within about 90 s when it is not faster than the processor.

## For the main CRATOR

- Port now: step 1 items 1, 4, 5, 6 and 7 (one ink analysis per box; OpenCV on one thread in the handwriting
  process; the checkpoint's batched fsync with its guarantee; the bounded window; the reader taking the processors
  the bubbles and JPG copies leave, with `jpg.done`). Items 2 and 3 are about printed details, SilverZone only.
- Port now too: the flat memory (`hw_runloop.write_in_order`; any long offline or AI reading benefits).
- Port later: steps 2 and 3 (the card) after they have run in SilverZone for some weeks: `hw_card.py`,
  `hw_columns.py`, `hw_adapters.py`, the `LocalZoneReader` routing and the hybrid, the Settings switch and the Process
  line, and the packaging change.
- With the card (item 36, generic, not SilverZone's): port Settings' **This computer's graphics card** with it, as one
  piece: `src/generic/hw_check.py`, `agent/graphics_card.py` (its router and the `GraphicsCheck` built in `create_app`,
  `stop_for_run` at a run's start and in Results' handwriting job), the `--hwCheck` dispatch in `main.py`,
  `web/src/api/graphicsCard.ts`, `web/src/components/GraphicsCard.tsx` (one line under the switch in
  `SettingsPage.tsx`), the Guide section `settings-graphics-check`, and the tests (`tests/test_hw_check.py`,
  `tests/test_graphics_card_agent.py`, `web/tests/GraphicsCard.test.tsx`). Without the card (plain `onnxruntime`) the
  panel says the graphics-card part is not installed and starts nothing, so it can ship before the packaging change;
  the main CRATOR's frozen build must keep `main.py --hwCheck` reachable in its runner (it is in `main()`, before the
  argument parser, like `--self-test`).

## Addendum (23 November 2026): the processor split for 2.5.0's workload (2.5.1)

- **Owner:** 2.5.0 on his office PC shows "no speed improvement"; approved "utilising the whole PC", with no change of
  quality in any way. Work package WP-S (branch `wp-s`).
- **The office run (its logs, 2,093 JPG sheets of three bundles, Offline only, the card, JPG copies on).** 16 logical
  processors (AMD family 25 model 80, 3.8 GHz: a Ryzen 7 5700G; the budget's 7 bubble threads, 4 readers, the card
  check's 14 processes all say 16), GTX 1650, 32 GB. Bubble reading 88.7 s (7 threads in 3 processes, 3+2+2); the
  handwriting 260 sheets behind when it ended and done 6.3 s later (+7 and +3 readers); finish 2.0 s: 97.8 s to the
  result files (about 78 min per lakh). Card busy 78.0 s of the 95 s reading (82 %), 77 batch shapes, 103 checks
  taking 97.8 s of the readers' processor time, 2,123 of 7,469 lines read again by the guard. When the copies ended is
  not recorded (their marker waits for the reading, ADR-063).
- **Emulated here.** The agent and every process it starts on the 16 logical processors of the 8 performance cores
  (affinity, inherited by every child: checked per process) and `os.cpu_count()` 16 (a private `sitecustomize`), the
  RTX 4060, an export of `53c0555`, the same three bundles (2,092 sheets; his folder had one more), a copy of
  Final_Template. Every reading equals the office PC's on all 2,092 sheets (129,704 record cells, 8,368 handwritten
  values, the status). The office PC is 2.7 to 3.8 times slower than this emulation (bubble stage 88.7 against 33 s;
  Settings' card check: processor 9.54 against 36.6 test sheets a second, card 57.0 against 144.5); a 5700G should be
  about 1.5 times slower: his power plan, memory and clocks are being asked.
- **What decides a run.** 2.5.0 read the 2,092 sheets in 34.2-34.8 s (8 runs; bubbles end 32.9-33.4, handwriting
  0.9-1.8 s later). The copies ended half way (16 s); after that a third of the 16 processors sat idle. Processor
  seconds: bubble workers about 170, the handwriting about 160 even with the card (the readers 111: the guard's
  re-reads about 62, the checks about 31, preparing about 18; the card's process 24; the reader's main process 23),
  the copies about 61. More bubble workers alone only moved the limit: 10 or 11 bubble threads ended the bubbles at
  22.6-24.4 s and the handwriting at 36.2-36.7 s. 2.4.0's split was made when the handwriting was the heavy part:
  2.4.0 on the same emulated PC read the batch in 63.0-63.5 s (handwriting 22,609 lines; bubbles 24.5-25.2 s), 2.5.0
  in 34.4-34.9 s; the correction check made 2.5.0's bubble stage 47 % more costly (117 to 172 processor seconds).

### Decisions

1. **Reader processes** beside the bubble workers on a computer of at most 16 logical processors
   (`cpu_budget.SPLIT_MOST`): `max(2, round(3n/8))` (`READER_SHARE`; was a quarter): 6 processors 2, 8 3, 12 4, 16 6.
   Above 16 the 2.5.0 rule stays (a quarter, 2 to 8; the copies held back): on this PC (28 processors, efficiency
   cores) 10 readers read the batch in 31.4-32.5 s against 2.5.0's 7 in 30.0-31.8 s (same sessions), 10 readers with
   10 bubble threads 32.4-32.5 s, 8 readers with 12 bubble threads 32.9 s, and 2.5.0's 7 readers with the copies below
   normal 30.7-31.6 s: no gain there, so 2.5.0's Balanced is kept exactly.
2. **The JPG copies beside a reading with offline handwriting** (up to 16 processors) are no longer held back from the
   bubble workers (`cpu_budget.jpg_below_normal`): `min(4, max(1, n // 4))` workers (`jpg_worker_reserve` keeps naming the copies'
   workers, so the Process screen's line is unchanged), each copy made at below-normal thread priority while the
   bubble reading or the handwriting reader is still at work and at normal priority after
   (`src/utils/power.yield_to_reading`, `agent/app.py` `reading_goes_on`, `run_compressor_job(yield_while=...)`). They
   take only the time the reading leaves. The scans' move waits for them as before (`run_end.after_run(wait_for=...)`).
   Without offline handwriting (Handwriting Off, AI only) and above 16 processors the copies are held back as in 2.5.0.
3. **Bubble workers**: `n - 1 - readers - AI reserve` (minus the copies above 16 processors, as before); Balanced by
   the same 65 % rule as before; with offline handwriting Maximum is Balanced on every computer
   (`MAXIMUM_ABOVE_BALANCED = 0`): on this PC more bubble workers than Balanced starved the reader (with 10 readers:
   11 bubble threads 28.5-30.9 s; 12: 30.9-31.4; 13: 29.4-29.9; 14: 30.1-30.8; 17: 30.8-32.5) and on 16 they gave
   nothing (8: 32.0-32.2 s, 9: 32.0-32.1 s), so Maximum can never read slower than Balanced. Resulting table (readers /
   bubble threads / JPG workers): 1 1/1/1, 2 1/1/1, 4 2/1/1, 6 2/3/1, 8 3/4/2, 12 4/7/3, 16 6/8/4 (copies below
   normal); 20 5/8/4, 28 7/10/4, 32 8/12/4 (2.5.0's Balanced, copies held back).
4. **Unchanged:** the AI reserve, the system's one, the reader's growth once the bubbles and the copies are done
   (`hwProcessesAfter`, `handwriting_processes_final`; with the new split little is left for it), the card, the
   guard, the checks against the processor, every reading.

### Measured (2,092 sheets unless said; the end of the reading = bubbles and handwriting done; two runs each)

| Computer (emulated) | 2.5.0 | this split | change |
|---|---|---|---|
| 6 processors (867 sheets) | 52.9 / 53.2 s | 32.8 / 32.5 s | -38 % |
| 8 processors (867 sheets) | 51.0 / 51.9 s | 24.5 / 24.0 s | -53 % |
| 12 processors | 47.0 / 47.0 s | 39.9 / 39.3 s | -16 % |
| 16 processors (the office PC) | 34.2-34.8 s (8 runs) | 32.0 / 32.2 s | -7 % |
| 28 processors (this PC, Balanced) | 30.0-31.8 s (7 runs) | 2.5.0's split kept (10 readers: 28.5-32.5 s) | none |
| 16, card off | 41.8 / 42.1 s | 39.1 / 39.6 s | -6 % |
| 16, Google batch (the local stages) | 34.9 / 35.3 s | 33.2 / 31.7 s | -7 % |

The copies ended before the result files were written in every run except on 6 processors (up to 1.8 s after; the
move waits). 2.5.0 gave the bubble workers 1 thread on 6 and on 8 processors with JPG copies and offline handwriting
(4 to the copies): the small computers gain most. Readings: every pair compared equal, record values, status, issues,
the correction check, the straightening, the handwriting rows, the CSV byte for byte, and the 2,092 JPG copies byte for
byte. Also tried and not taken: the bubble reader at below-normal priority (no better than the copies below normal,
and it would slow a run whenever the owner works beside it); more readers (8 on 16: no better, also with the card
off); bubble workers above Balanced (above); the copies below normal with 2.5.0's split (no gain).

The final code against 2.5.0 on the emulated office PC, the same 2,092 sheets: Balanced gave 8 bubble threads in 4
processes, every sheet handed over to the reader; every record value, every handwriting row, the CSV byte for byte,
the `.mdb` cell for cell (70 columns x 2,092 rows through ACE) and the 2,092 JPG copies byte for byte equal. Its
timing in one session (with about two processors of other programs' work on this PC): 16 processors 34.1 / 33.0 s
against 2.5.0's 35.9 / 35.6 s (-6 %); 8 processors 24.8 s and 6 processors 33.0 s (867 sheets; 2.5.0 51-53 s);
card off 40.3 s (2.5.0 41.8 / 42.1 s earlier).

### The checks and the guard (asked, not changed)

On the emulated office PC the readers' processor time is 55 % the guard's re-reads (28 % of the contact lines lie near
a decision), 28 % the checks against the processor (about 70 of the 92 are each batch shape's first, the rest the
random 1 in 20) and 17 % preparing. Measured: the random checks off saved 10 processor seconds and 0.7 s of 34.5
(2 %); the guard off (measurement only) 4 s (11 %). Lowering the random rate keeps item 32's guarantee only with a
lower limit: at 1 in 50 the gap to the unchecked lines grows to 2.9e-4 x ln 50 = 1.13e-3 and `AUDIT_LIMIT` must fall to
0.0045 (3.04 x (1.48e-3 + 1.13e-3) = 7.94e-3 < EPS / 2), for about 1.5 % of a run's processor time. Checking only
until the card has proven itself in the reading leaves the unchecked share unbounded (about 1,500 times the checked at
1 lakh: the limit would have to come down to the level of a healthy card) and a card that goes wrong later in a
reading would never be caught or its sheets read again: a weaker guarantee. Both left as they are.

### Expected on the office PC (an estimate, not measured there)

The split's -7 % on the reading there: about 97.8 to 91-93 s for the same batch (78 to about 72-74 min per lakh). His
card was 82 % busy; a shorter reading brings it nearer its limit, where the hybrid reads sheets beside it with the six
readers. The larger question is why his processor is 2.7-3.8 times slower than expected (asked).
