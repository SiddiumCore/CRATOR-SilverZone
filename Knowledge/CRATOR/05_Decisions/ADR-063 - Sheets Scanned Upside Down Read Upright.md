---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-22
tags: [crator, decision/adr, engine, alignment, orientation, jpg-copies, results]
---

# ADR-063: Sheets scanned upside down are read, copied and shown upright

- Status: built and tested in source on 22 November 2026 (branch `wp-r`, from `launch` at `bb079b4`). Generic: for
  the main CRATOR (see "For the main CRATOR"); the JPG-copy part follows SilverZone's copies with the run
  ([[Knowledge/CRATOR/05_Decisions/ADR-054 - Bundle Batches, Shared Output Folders, JPG Copies on Process|ADR-054]]).
- Builds on [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]] (the engine, the scan -> page matrix),
  [[Knowledge/CRATOR/05_Decisions/ADR-035 - Wrong Marker Frames Refused or Flagged|ADR-035]] (the frame check against the
  template's picture), [[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]],
  [[Knowledge/CRATOR/05_Decisions/ADR-041 - Marker Repair and Upright Crop Check|ADR-041]],
  [[Knowledge/CRATOR/05_Decisions/ADR-057 - Scans Moved to Processed_files and Error_files, Sheet Count in File Names|ADR-057]].

## Context

Owner, 22 November 2026: "Is it possible to rotate the omr to the correct position, if its rotated 180 degrees. It
will not be rotated 90 degrees. You can do this after the crop or before, whatever you like. But remember to make it
efficient and fast, it should not slow down the performance, but a little is fine if its for accuracy. Test
everything." His answers: only 180 degrees; a sheet scanned upside down is read exactly as if it had been scanned
upright (bubbles, barcodes, the handwritten contact box, the printed-details check, everything); CRATOR's JPG copy of
it is saved upright and Results shows it upright; the scan itself is never changed. An upright sheet is never turned.

**What happened before this change (measured, phase 1).** The owner's corner marker is concentric rings, the same in
every corner. A scan turned 180 degrees therefore straightens as well as an upright one (`MarkerCrop` finds four
markers; the corners are ordered by position), onto a page that is upside down, with a square frame, so the frame
check (ADR-035) never compares its print. 300 of the owner's sheets (100 each of MBDL001, EBDL002, EBDL004), turned
losslessly and turned and saved again as JPEG: every one read, **none refused, none to Error_files**, 299 "review"
(1 error, the same no-markers sheet as upright), every sheet's answers wrong (13,723 answer cells over 299 sheets),
all three barcodes "unread", the contact box and printed details cut from the wrong places. With Intelligence on the
same 299 were "review" for the unread barcodes only. **One real upside-down scan was found in his batches:
EBDL002/EBDL0020114.jpg** (looked at): read before as "review", barcodes unread, 46 of its 72 values wrong; read now
as "ok" with its barcodes, every value the same as the same pixels turned upright by hand.

## Decisions

### 1. The test, after the frame is found (`src/generic/orientation.py`)

`runner.straighten_checked` (same name and arguments; the old body is `_straighten_frame`) straightens the sheet as
before, then compares the straightened page with the template's picture (`reference.jpg`, read once per reader by
`frame_check.LazyReference`, which prepares the test's print beside the frame check's): the share of the picture's
ink within one pixel of the page's ink, the picture as it is (`upright`) and turned 180 degrees (`turned`), at
192 x 192 (averaged down by 3, then resized; blur sigma 2.5, ink = 12 grey levels darker than its blur; a 3x3 cross
dilation is the frame check's "within one pixel"). Cost: 0.23 to 0.25 ms a sheet on one thread (fastest of 5; about
0.5 % of a sheet's 39 to 52 ms; 0.55 ms with 6 processes busy).

Every reader that straightens goes through it: the bubble worker, the handwriting reader when it straightens a sheet
itself (`_Aligner.align`), the drawer's Test (`review.test_template_on_sheets` -> `SheetProcessor`) and the drawer's
"another picture of the sheet" (`template_sheet.sheet_in_template`). A template without a picture, or with too little
print in it (under 200 ink pixels at 192 x 192), is not tested: everything as before.

### 2. The rule (named constants, with where they come from)

`TURN_MARGIN = 0.15`, `TURN_FLOOR = 0.40`: a way wins clearly when it beats the other by 0.15 and reaches 0.40.
Measured on every sheet of MBDL001, EBDL002 and EBDL004 (7,138 sheets, one sheet design, his template
"Final_Template"), each as scanned, turned losslessly, and turned and saved again as JPEG at the scanner's quality
(PIL quality 75, 4:2:2): 21,349 straightened pages (21 sheets straighten neither way, as before). The right way
scored at least **0.502** (0.1 %: 0.528), the wrong way at most **0.365** (99.9 %: 0.333), and the right way beat
the wrong way by at least **0.259** (median 0.524) on every page. Another sheet design read with that template (EBSR002,
150 sheets): 0.03 to 0.09 apart, never clear. The built-in designer and olympiad pictures differ from themselves
turned by 0.42 to 0.83 (the exam grids are the most alike turned). Rules from 0.05 / 0.30 to 0.20 / 0.45 made no
wrong decision on those pages either; 0.15 / 0.40 leaves an upright sheet 0.41 short of being turned and turns the
least clear turned page with 0.11 to spare.

### 3. A turned sheet is read from the scan turned; the turn goes into the matrix

When the page is clearly turned, the grey scan is turned (`cv2.rotate`, exact) and straightened again the same way;
the result is kept only if its page is clearly upright by the same rule (a second, independent measure). So the page,
the answers, the Decide answers and every bubble statistic are exactly those of an upright scan. The turn is folded
into the scan -> page matrix (`orientation.fold`: `matrix @ T`, T the turn of the scan; the marker centres too), so the
record's `M` (page -> scan), the handwriting stage file and every later cut from the scan file give the upright
pixels. Measured: codes, ICR combs, handwriting boxes, the printed check's crops, Results' frame and extent views and
the AI crops cut from the turned scan with that matrix are **identical pixel for pixel** to the upright cuts. (Folding
the turn into the first frame without straightening again was rejected: that frame lies about 2 px off, the page
differs by 10 grey levels on average, and borderline marks could change.)

### 4. A frame the checks refuse

A frame the crop or frame check refuses is tried turned when its page lines up better turned than upright, however
little: the frame check refuses an upside-down sheet whose frame is far from square (its print does not line up
upright), and turned the same frame can pass. The owner's EBDL0040098 (an odd scan, smaller on the page) turned: 0.30
against 0.27, refused as scanned, read upright this way. A refused frame that lines up no better turned (an upright
sheet, a template that does not fit) is not searched again: a batch read with the wrong template is still searched
once a sheet (2 November 2026: a second search made such a batch about 30 % slower). Nothing found at all (no markers):
as before.

### 5. Not clear: read as scanned, recorded

A page clear neither way is read as scanned, exactly as before; the record keeps `"orient": [upright, turned]` and
`run.json` counts them (`orientUnsure`). No flag, no status change (the task master's decision). None on the owner's
three batches; every sheet of a batch read with another design's template (EBSR002 with Final_Template).

### 6. What the record, the screens and the files show

- Record line: `"turned": 1` on a turned sheet only; an upright, clear sheet's line has no new key (its record is byte
  for byte as before). `run.json`: `"turned": N` when N > 0.
- Process, the finished panel: "3 sheets scanned upside down: read and shown upright." (only when some were).
- Results, the sheet panel under the file name: "Scanned upside down: read and shown upright". The picture is the
  aligned page warped from the scan through `M`, so it is upright with nothing else changed.
- Result files: unchanged columns and rules; a turned sheet's answers, codes and handwriting are the upright ones.
  `File`, `Folder`, `File Path` and the scan's fingerprint and SHA-256 are the file's own: the scan is never changed,
  and the move to Processed_files moves it as it is.

### 7. The JPG copy of a turned sheet is made again upright (`src/generic/turned_copies.py`)

A run's JPG copies are made beside the reading and about as fast (18.7 ms a copy), so a copy is usually made before
its sheet is read. The run's copy job makes every copy as before, then (still "running") waits for the bubble reading
to end (`reading_ended`, set by the run's watcher after the bubble reader exits, and in its `finally`, however the run
ends), reads the run's own record (its `runId`; a stopped run's record is not put in place, so nothing is turned) and
makes the copy of each turned sheet again from its scan, turned upright (`compress_image_file(turn=True)`: the same
name, size, quality and DPI). Every copy, first or again, is written under a temporary name and put in place in one
step by `patient_io.replace_patiently` (tried again while a reader holds the old copy), so a reader never sees a half
written copy. The scans move after the run waits for the copy job (`copies_done`), so it starts after the copies are
made again. The handwriting reader's last increase of processes waits for the bubble reading and the copies anyway
(ADR-059), so it is not delayed. Cost: one copy per turned sheet (about 19 ms). JPG copies made alone (Process,
compress only) have no template: they keep the scan's orientation (the task master's decision).

### 8. What does not change

- The scan files: never written. The batch's marker size hint (ADR-038) is the same upright and turned (141 sheets).
- **A record made before this change** keeps what it holds: Results shows its pictures and Read handwriting again cuts
  its boxes with the matrix in the record (an upside-down sheet stays read upside down); nothing turns it silently.
  Only a sheet whose recorded matrix cannot be reused (its scan changed since, or a record from before 7 October 2026
  without fingerprints) is straightened again by the handwriting reader, now with the test. **Such batches must be
  processed again** to read their upside-down sheets upright (the owner's EBDL002 results hold EBDL0020114 read upside
  down).
- Auto-calibration (`calibrate.py`) straightens its sample sheets with `template.straighten`, without the frame check
  or this test: not changed (a turned sample sheet there still shifts the offset it finds; see Known).

## Rejected

- A test on the raw scan before the marker search (the whole scan against the picture at 48 x 68): its margin went
  below zero on real upright sheets (EBDL0040098 -0.14, MBDL0012129 -0.11), and it cost more (1.7 to 4 ms).
- The frame check's own measure at 384 x 384: the same separation (smallest gap 0.292), four times the cost.
- A correlation of the page and the picture at 48 x 64: cheaper still, but the right way fell to 0.25 on real pages
  (no clean floor).
- Reading the bubbles both ways and keeping the more bubble-like: twice the cost, and no generic measure.
- A "turned" flag that every later reader applies to the scan: ten and more places (three handwriting paths, the
  printed check, the AI batch, four review paths, Results, Evaluate's checked sheets, the drawer); folding the turn
  into the matrix gives them the upright pixels unchanged.
- Turning the scan file on disk, or keeping a turned copy: the owner's scans are never changed.
- The copy job deciding by itself (a marker search a copy) or waiting for each sheet's reading (signals between the
  reading processes and the agent for a rare case).

## Tests

`tests/test_upside_down.py` (19): the rule's constants and boundaries; no test without a usable picture; on the
repository's two sample sheets an upright sheet is never turned and its frame is today's, a turned one is read from the
upright page with the matrix `upright @ T` and the marker centres turned, and before this change the same scan
straightened onto an upside-down page; every cut (codes, combs, boxes, the printed check's crops, region and page
views) identical, the drawer's picture around the frame identical where both reach (its edge may fall one pixel
further); another design's picture: not clear, today's frame, `orient` kept; refused frames tried turned only when
they look turned, searched once otherwise; a turned page not confirmed after turning is read as scanned; the record of
a turned sheet equals the upright's but for path, folder, fingerprint, hash, `M` and `turned`; a run's counts
(`turned`, `orientUnsure`); an upright run's `sheets.jsonl` byte for byte the one written by the frame alone; the three
ways the handwriting reader takes the matrix (the run's stage, the record, its own straightening) cut the upright boxes;
Results' pictures; a record made before keeps its matrix; the copy of a turned scan made upright with the same size and
DPI; a copy made again 15 times while another thread lists and decodes the folder is never seen broken or missing, and
waits for a reader holding it open; the turned sheets of a record (only the run's own) and their copies; through the
agent, a run with copies and the scans move: the turned sheet's copy made again once while both scans are still in
place, then the move, the copy upright, the status's count, the sheet's flag, values and picture the upright one's.
Existing tests changed: `test_frame_check.py` (ordinary sheets now load the picture once per reader, never once a
sheet: was "never"), `test_marker_repair.py` unchanged and passing (a refused sheet is still searched once).

Real batches and the agent end to end: see "Measured" below.

## Measured

- **Old against new, every sheet of the three batches** (bubble reading, codes and `M`; originals, 8 workers): MBDL001
  2,727 and EBDL004 2,425 records byte for byte today's; EBDL002 1,986 the same but EBDL0020114, turned. Earlier the same
  night with the phase-1 prototype: MBDL001 three times, the same.
- **300 sheets, lossless, upright against turned** (main.py as the agent runs it, then Offline handwriting through the
  record, then the result files; printed values read every time): every record field, every handwriting row and every
  CSV cell the same but FILENM (the full path); the upright run's `sheets.jsonl`, `handwriting.jsonl` and CSV byte for
  byte today's. Turned and saved again as JPEG: as many differences as one more JPEG save of the upright scans gives
  (1 against 2 answer cells, 4 against 4 Decide sheets, 118 against 69 handwriting values over 300 sheets): JPEG
  noise, not the turn.
- **End to end on a private agent** (wp-r worktree, port 5901, at most 8 processes, Offline handwriting on the
  processor, printed values read every time, AI blocked). A: 300 of the owner's sheets (100 of each batch) upright,
  lossless PNG, in their bundle folders; B: the same, every fifth turned (60):

  | Compared, B against A | Result |
  |---|---|
  | CSV, Excel, Access (300 rows each) | every cell the same but FILENM (the scan's full path) |
  | Records | the same but path (300), and on the 60 turned: `M`, fingerprint, SHA-256, `turned` |
  | Counts, status | 61 ok, 238 review, 1 error both; `turned` 60 in run.json and the run's status; no `orient` |
  | Handwriting rows (contact box, printed details) | 300 of 300 the same |
  | Read handwriting again on B (Results) | 300 rows, `handwriting.jsonl` byte for byte the run's |
  | Results, 92 sheets (all 60 turned) | the flag right on 92; pictures (frame and extent) 184 of 184 byte for byte |
  | Drawer Test, a turned sheet and its upright twin | the same values, status and picture |

  C: 60 of the owner's JPGs (copies), 12 replaced by a turned copy saved again at the scanner's quality, read with
  JPG copies and the scans moved; C0: the same 60 upright, copies only. 12 sheets turned (the 12 made); the job said
  "Made 12 copies again, upright"; each of their copies 1.2 to 1.4 grey levels from C0's copy of the upright original
  (two JPEG saves apart; 29 to 34 left turned); the 48 other copies byte for byte C0's; no temporary file left; the 60
  scans moved to Processed_files, every one byte for byte as before.
- **Speed.** The test 0.23 ms a sheet on one thread (median and fastest of 5, 100 MBDL001 pages; a sheet costs 38.5
  ms before, 38.8 ms now on one thread, in a quiet pair of measures); one more straightening (15 to 25 ms) a turned
  sheet. The bubble reading of MBDL001 with 13 workers, three pairs alternating under HEAVY.lock, the final code:
  before 15.7 / 18.6 / 17.5 s (10,394 / 8,782 / 9,367 sheets a minute), now 16.1 / 16.7 / 18.1 s (10,162 / 9,776 /
  9,025), every record byte for byte the same; the phase-1 prototype the same way: 16.0 / 20.0 / 23.6 s against 17.0 /
  16.7 / 23.2 s. Whole runs on this shared PC vary about 20 %; the effect does not show. At 1 lakh sheets: about 25 s
  of processor time in all (about 2 s with 13 workers), 20 ms more for each turned sheet.

## Known

- Only 180 degrees (the owner: never 90). A sheet turned 90 degrees is refused as before (its frame has the wrong
  shape).
- The thresholds were measured on one sheet design; a template whose print looks much the same turned (a page that is
  all bubble grid) gives more "not clear" sheets: read as scanned, never turned wrongly.
- Added 23 December 2026: "not clear" now has a consequence. Such a page (`orient` in its record) is asked whether other
  print stands in the template's bubble places; then it is a sheet of another form and an error ([[Knowledge/CRATOR/05_Decisions/ADR-073 - A Sheet of Another Form Is an Error, a Warning Before the Run|ADR-073]]).
  The test itself and what it turns are unchanged.
- Auto-calibration does not test orientation (decision 8). The drawer's new template from a scan (no picture yet) is
  drawn on the scan as uploaded.
- The finding of phase 1, for the printed details (not this change): with "read it once" on, two readings of the same
  sheets gave a different Subject_Printed on 2 of 300 sheets.

## For the main CRATOR

Port as one piece: `src/generic/orientation.py`; `runner.straighten_checked` (the test after `_straighten_frame`, the
`first` hand-over of a refused frame), the record keys in `SheetProcessor._process`, the counts in `GenericRun._run`
and `RecordSink.orientation_counts`; `frame_check.LazyReference.orientation`; `Straightened.turned` / `orient`;
`api.run_sheet`'s `turned` and the run status's `turned` (`read_run_counts`); the two lines on Results and Process;
`jpg_compressor.compress_image_file(turn=)` with its one-step replace (`patient_io.replace_patiently`). The copy part
(`src/generic/turned_copies.py`, `upright=` on `begin_compression` / `run_compressor_job`, `reading_ended` in
`start_run`) only where JPG copies are made with a run; **the main CRATOR's JPG compression is on Tools, with no
template and no reading: its copies keep the scan's orientation.** It has no `result_files.py` and no scans move:
nothing else to change there. Tests: `tests/test_upside_down.py` (its agent test uses SilverZone's bundle layout for
the copies; without copies with a run, leave that test out).
