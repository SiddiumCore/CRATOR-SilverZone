---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-11-14
tags: [crator, decision/adr, handwriting, offline-reader, performance, directml, silverzone]
---

# ADR-059: Offline handwriting faster on the processor, and on the graphics card, with every reading unchanged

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

### Step 1: the processor, the same readings, less work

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
   `EPS` = 0.01: the two best groups of every frame (which character, or none) and every character's probability
   against the 0.90 "unclear" limit (`handwriting_local.near_decision`). Otherwise the line's own production batch is
   read again on the processor, exactly as production reads it, and that reading is used. A card whose probabilities
   differ from the processor's by less than EPS / 2 therefore decides exactly as the processor everywhere. Measured on
   the owner's four batches: the largest difference 4.9e-4 (against 5e-3); 10-14% of lines re-read.
12. **Self-check and audit.** The first 8 batches and every 50th after are also run on the processor inside the card
   process; a difference over EPS / 4 drops the card.
13. **Never a lie.** ONNX Runtime's Python API silently retries on the processor when a provider fails, even while the
   session is created (seen in phase 1: a CUDA "GPU" result that was the processor's). The session's fallback is
   disabled and its real provider checked (`DmlExecutionProvider` first); otherwise the card is refused.
14. **The card, chosen deliberately** (`hw_adapters`, DXGI, the same order DirectML's `device_id` uses): a hardware
   adapter of NVIDIA, AMD or Intel with at least 1 GB of its own memory, the one with the most; software adapters,
   virtual and remote displays and integrated graphics are left out. On this PC DXGI lists the RTX 4060 three times
   (two virtual displays draw with it); DirectML runs on all three at the same speed, and the first is taken.
15. **Watchdog.** A batch not answered in 20 s (120 s for a new shape), or a card three batches running 15 times
   slower than its best (spilling into system memory), is dropped like a failed card.
16. **Fallback.** Any failure (an error from the card or its driver, the card process dying or hanging, a fault in
   this code's own threads) ends the card process; every sheet not yet answered is read again on the processor from
   the lines the coordinator still holds, and the rest of the reading uses the processor. No sheet is lost, no
   reading changes.
17. **One reading per card**: a named lock (`Local\CRATOR-handwriting-card-<LUID>`, released when the process ends);
   a second reading at the same time reads on the processor and says so.
18. **Plain onnxruntime** (no DirectML provider): the processor, no error and nothing that looks like a fault.
19. **Small readings** (under 40 sheets) read on the processor: starting the card costs more than it saves.
20. **What the user sees.** Settings > Processing defaults: **Read handwriting on the graphics card**: **Automatic**
   (default) / **Off**; it is sent with every run and with Results' **Read handwriting**. Under the Process screen's
   handwriting bar, the reader's latest `CRATOR_HW_DEVICE` line: "Reading handwriting on the graphics card (NVIDIA
   GeForce RTX 4060)", "Reading handwriting on the processor", "... (turned off in Settings)", "... (the graphics card
   is in use by another reading)", "... (no graphics card with its own memory was found)", "The graphics card stopped
   (the graphics card stopped answering); reading continues on the processor". The card's own error text never
   reaches the screen; it is kept in `run.json`.
21. **Recorded.** `handwriting.device.json` beside the readings, and `run.json` `handwriting.device`: `used`, `name`,
   `reason`, `detail`, `lines`, `linesReread`, `sheetsReread`, `largestDrift`, `audits`, `dropped`, `cardSeconds`.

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

Also: the whole app (agent and worker) under `onnxruntime-directml` in a private venv, a real run of 450 sheets
through the agent: the status said "Reading handwriting on the graphics card (NVIDIA GeForce RTX 4060)", `run.json`
recorded the card (6,152 lines, 791 re-read, largest drift 8.9e-4), and its CSV is byte for byte the CSV of the same
run under plain `onnxruntime` ("Reading handwriting on the processor", nothing in the agent's log that looks like a
fault). A card reading started while another held the card read on the processor ("the graphics card is in use by
another reading"), with the same readings.

**Speed: the handwriting pass after the bubbles** (every sheet's straightening staged, nothing else running; this
PC: 28 logical processors, RTX 4060, 4,713 sheets of MBDL001 + EBDL002, 16 readers, each run twice; a 6-processor
PC emulated by pinning the whole reading to 6 logical processors, EBDL002's 1,986 sheets, the readers each version
takes there once the bubbles and JPG copies are done):

| | This PC | 1,07,000 sheets | 6 processors | 1,07,000 sheets |
|---|---|---|---|---|
| Before (`launch`) | 21.3 / 21.0 sheets/s | 1 h 24 min | 2 readers: 5.9 sheets/s | 5 h 0 min |
| Step 1 | 22.3 / 22.5 | 1 h 20 min | 4 readers: 9.8 | 3 h 3 min |
| Step 2, the card | 22.7 / 23.6 | 1 h 17 min | 4 readers + card: 19.9 | 1 h 30 min |

On this PC the readers were already 16 before; step 1's gain there is the coordinator's processor time (2.6 cores
before, 1.3 after, 0.8 with the card). With the card the card is the limit on both PCs: its own time was 153 s of
200-208 s here and 73 s of 100 s on 6 processors; 11.4% of lines were re-read on the processor (the guard), and the
processor's share per sheet is ~80 ms (crops 7, line tests 21, printed check 26, re-reads 26) against ~350 ms before.

**1 lakh soak** (bubbles and handwriting together as the agent runs them, 10 bubble workers, 7 readers then 16,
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

## Consequences and risks

- The guard re-reads 10-14% of lines on the processor; with the card those re-reads and the preparation are the
  processor's whole share.
- A different card or driver could differ more than this one: the self-check and the audits drop it then, and the
  readings stay the processor's.
- `largestDrift` is from the audits (one batch in 50), not every line (1.2e-3 at most in 1 lakh, limit 2.5e-3).
- With this card the card is the limit (~23 sheets/s): on a PC with many processors it is no faster than 16
  processor readers; the gain is on small PCs (6 processors: 1 h 30 min against 5 h for 1,07,000).
- The card process commits ~4 GB (working set ~2 GB) and the card ~1.6 GB of its memory while it reads.
- After **Stop handwriting only** the record in `run.json` is the one written at the start (0 lines): the reading
  is stopped by killing its processes.
- Results' **Read handwriting** sends the stored Settings choice and leaves `handwriting.device.json` beside the
  readings, but does not write `run.json`'s `handwriting.device`.

## For the main CRATOR

- Port now: step 1 items 1, 4, 5, 6 and 7 (one ink analysis per box; OpenCV on one thread in the handwriting
  process; the checkpoint's batched fsync with its guarantee; the bounded window; the reader taking the processors
  the bubbles and JPG copies leave, with `jpg.done`). Items 2 and 3 are about printed details, SilverZone only.
- Port later: step 2 (the card) after it has run in SilverZone for some weeks: `hw_card.py`, `hw_adapters.py`, the
  `LocalZoneReader` routing, the Settings switch and the Process line, and the packaging change.
