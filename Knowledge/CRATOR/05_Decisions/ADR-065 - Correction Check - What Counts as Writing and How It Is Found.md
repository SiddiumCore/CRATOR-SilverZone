---
type: decision
status: proposed
platforms: [windows]
last_verified: 2026-11-23
tags: [crator, decision/adr, printed-details, correction, model, silverzone]
---

# ADR-065: Correction check: what counts as writing and how it is found

- Status: built and measured in source on 22-23 November 2026 (branch `wp-q`, on `launch` = published 2.4.0); this is
  round 3 (23 November, night). The correction window of ADR-064 (`src/generic/correction.py`: `correction_marks`,
  `correction_prepare`) calls this module (WP-K's integration of round 2 passed its checks). SilverZone only: the
  printed-details check is SilverZone-only, so this is not in `Update_this.md`. **Operating point: the owner's
  "balanced" rule** (about 92 % of corrections caught, about 83 % of marked sheets real): the threshold of the
  highest recall whose pooled cross-validated precision is at least 85 %, written in the module: `THRESHOLD` = 0.60,
  which measures 85.9 % precision at 89.5 % recall, marking 3.9 % of sheets. The original targets (90 % at 97 %) are
  not reached; the whole curve is below.
- Builds on ADR-055 (printed details corrected by hand) and ADR-064 (printed details: the correction window only).

## Context

The ERP prints each sheet's details (school and city line, participant's and parent's names, class, section,
serial, subject, paper type, two printed codes). On 22 November 2026 the owner stopped their reading and asked for one
answer, the Correction column (1 or 0): "if there are any correction on the names or school name or anything for that
matter, our program should be able to inform in the Excel in the correction column ... the correction should be
accurately detectable", and to put corrections on sheets ourselves and check that they are found.

WP-P measured the check of that day (`printed_check.marks`, ADR-055) on 1,260 synthetic single-mark corrections drawn
on clean sheets of his batches: it found 46.7 % (the school name 6.4 %, the paper type 1.5 %: it never looks there);
a two-hour rule prototype over every printed detail found 69 % but marked 11 of 420 unmarked twins.

## What counts

First answer (afternoon): any pen or pencil mark of about 1.5 mm or more. On his 7,117 aligned sheets that marks
about 14 %, most of it stray lines. His final answer (evening): "my final goal is if there are any corrections either
in name, class, section or anything, our program should catch it ... I don't want to give the team so many sheets
just to check and find nothing; 2 lakh sheets is a lot to open." The task master's definition from those words
(tightened for lines on 23 November; the owner, 23 November: notes count):

- a correction (marked): handwritten letters or digits anywhere in the window (a value written beside, above, below or
  in place of a printed detail, or a note); a line drawn through printed text roughly along the text line (within
  about 30 degrees of it) that crosses at least two characters, or most of a 1-3 character value, or an X over a
  value; letters or digits written over printed ones, or a printed character inked out; a circle or box drawn round a
  printed detail;
- not a correction: a tick; an underline with nothing written; a stray line, dot or scratch, also one that touches or
  crosses one letter of a longer word steeply or at its edge, starts or ends at a letter, or is a short tail;
  smudges, folds, bleed-through, scanner streaks and borders; faint pencil traces that are not letters; print taken
  for writing (bold, smeared or offset print).

`POLICY` in `correction_marks.py` is the one setting: `"corrections"` (the default, the definition above) or `"P1"`
(any mark: its longest side at least `MIN_EXTENT` = 9 px, 1.5 mm at 150 dpi, and at least `MIN_INK` = 25 ink
pixels). The size floor applies to both. Red is never ignored (teachers correct in red; the sheet's red labels are
print).

## Decision: how it is found (`src/generic/correction_marks.py`)

`marks(crop, value_rects, ignore_rects, reference, prepared, policy=None) -> {"marked", "pen", "dark", "where"}` and
`prepare(reference, shape, value_rects)`: the signatures of ADR-064's `correction_marks` / `correction_prepare`.

1. **Inputs, from the template only** (nothing of this sheet design is written in the code): the window's crop
   (colour, one pixel per template unit), the print boxes and the areas not looked at, and the template picture's crop
   of the window. `prepare` (once per window and crop size) turns the picture into fixed print (left out inside the
   print boxes: there the picture shows the template sheet's own names) and blank paper.
2. **The finder** (`models/correction_marks.onnx`, v9, 12,697 weights, onnxruntime CPU, one thread, no spinning,
   full graph optimisation, one session per process shared by threads): a small fully convolutional net that looks at
   the window at **half its resolution** (`FINDER_SCALE` = 2: the crop's ink per channel against its paper and the
   fixed print, resized; four times less to compute) and gives every 8 x 8 pixel cell the chance that it holds
   writing (pen or pencil, any colour) rather than print, paper, scanner noise or the scan's edges. The chances are
   spread linearly over the crop's 4 x 4 cells; cells at `CELL_CHANCE` = 0.5 or more are grouped into marks, measured
   on the crop's own full-resolution pixels. A coloured-ink backstop adds red ink where the template picture has no
   print and blue, violet or green ink anywhere, away from this sheet's black ink. **Areas not looked at** (the
   caller's `ignore_rects`: the barcodes inside the window) are seen too (`ZONES_SEEN`): a mark counts only by its part
   outside them (writing lying wholly on a barcode never counts; a circle round the paper type running into its
   barcode is measured whole). Under `"P1"` a mark of the size floor counts.
3. **The second stage** (policy `"corrections"`): for each mark of the size floor, 49 features (`FEATURES`: size,
   stroke, shape, Hu moments, colour, darkness, its ink and stroke against the print beside it; against this sheet's
   printed text: on it, through the middle of its line, below, above, enclosing it, how many printed letters it
   touches and crosses, whether it ends at a letter, how much of the printed row it spans; the gap to the print boxes;
   the gap to the window's edges and how far it runs along one; a tick's V: where its lowest point lies, the slopes of
   its two arms, how well two straight arms fit) and boosted trees over them (200 trees of depth 3, the generated
   module `correction_stage2.py`, no model file, no new dependency). A mark is a correction at a chance of
   `THRESHOLD` = 0.60 or more: **the operating rule** fixed before the clean test and written in the data module
   (`TARGET_PRECISION` = 0.85): the threshold of the highest recall whose pooled out-of-fold precision (the old and
   the fresh labelled sheets, nested cross-validation by sheet, weighted by the sample design) is at least 85 %, for
   three threshold steps in a row.
4. `marked` = any mark counts; `where` = the counted marks' rectangles (relative to the crop) for the drawer's Test.
   The second stage runs only on sheets with a candidate mark.

The answer depends on the sheet alone: no state between sheets, the same crop gives the same answer in any batch and
order (checked by the tests; the module's verdicts were rerun on all 7,117 old and 6,122 fresh sheets).

### What it was trained on (and what is not in the repository)

The owner's own scans, which stay on his PC; **nothing of them is in this repository** (no crops, no lists of sheet
names, no images; the tests draw their pictures from scratch). Only the weights and the trees are here. Scripts:
`tools/correction_model/` (README: inputs, steps, seed, versions).

- The finder: 3,966 clean windows of MBDL001, EBDL002 and EBDL004 and (round 3) the 1,218 windows of the fresh set
  (seven JPG batches DBDL004, DBDL006, GBDL008, HBDL007, IBDL001, IBDL002, TBDL002) that WP-M labelled clean, with
  synthetic marks drawn on the scan and saved again with the scanner's own JPEG tables: strikes, underlines, circles,
  ticks, crosses, scribbles, letters written over, words and letters (handwriting fonts and real handwriting cut from
  the boxes at the bottom of 400 other sheets), real answer-grid marks, stray lines, curves; blue / black ballpoint,
  blue / black gel, red, green, violet, HB and light pencil; dots under the size floor labelled not writing; "fixed
  print" put on the crop and the template picture together; scanner streaks; print letters an earlier model took for
  writing shown more often; scans changed in ways the batches rarely show (round 2): a dark scanner border, the lid
  beyond the paper's edge, a punch hole or an edge shadow at any edge; JPEG of another encoder; another resolution;
  and (round 3) the black print of the print boxes shifted by up to 10 x 14 px against the red labels and the template
  picture (all rows together or each on its own: a printer feeding the sheet a little off). v7 at full resolution,
  then v8 and v9 retrained from it at half resolution (26,000 steps).
- The second stage: the owner's sheets labelled by eye, **pooled**: WP-L's 1,385 sheets of the three old batches (a
  stratified sample: all 973 sheets the any-mark finder v4 marks, the 12 more the check of that day marks, 400 random
  others) and WP-M's 2,441 sheets of the fresh set (the union of the sheets any detector marked, 2,013 + 29, and 400
  random others), every candidate mark of every sheet with a correction or with a mark on or near print outlined,
  numbered and given a kind (WP-L: 1,282 marks; WP-M: 1,838 marks, reviewed). A candidate takes its mark's kind; every
  candidate of a sheet without a correction is not one. Added: the candidates that changed scans make on 800 clean
  training sheets (not corrections). Fitted for the owner's definition (any correction, notes included: "V2").

## Measured

The real labels are the target. Every second-stage number on real sheets below is **nested 5-fold cross-validation**
over all 3,826 labelled sheets, old and fresh pooled (outer folds by sheet, stratified by batch; inside each, 5 more
folds choose the threshold by the operating rule; the model fitted on the outer training part only), with the finder
v9. "Design-weighted" weights each labelled sheet by its stratum's size over its labelled count, so the numbers stand
for all aligned sheets (13,239: 7,117 old, 6,122 fresh). The final measurement is WP-K's, once, on the owner's second
clean set, after the freeze.

### Real sheets: the whole precision / recall curve (V2, out-of-fold, design-weighted)

| threshold | pooled: precision / recall | marked, at 15 lakh | old three batches | fresh set |
| --- | --- | --- | --- | --- |
| 0.06 | 44.4 % / 97.6 % | 8.25 %, 123,700 | 51.4 % / 96.8 % | 37.9 % / 98.6 % |
| 0.10 | 50.0 % / 96.8 % | 7.26 %, 108,900 | 58.1 % / 96.4 % | 42.5 % / 97.2 % |
| 0.20 | 62.5 % / 94.8 % | 5.70 %, 85,400 | 69.2 % / 94.3 % | 55.5 % / 95.4 % |
| 0.30 | 70.5 % / 92.6 % | 4.93 %, 73,900 | 75.7 % / 91.4 % | 65.0 % / 94.0 % |
| 0.40 | 77.4 % / 91.3 % | 4.43 %, 66,500 | 79.7 % / 90.4 % | 74.6 % / 92.6 % |
| 0.50 | 82.9 % / 90.7 % | 4.11 %, 61,700 | 83.0 % / 89.3 % | 82.7 % / 92.6 % |
| **0.60 (the rule, shipped)** | **85.9 % / 89.5 %** | **3.92 %, 58,700** | 84.8 % / 88.2 % | 87.2 % / 91.2 % |
| 0.70 | 87.7 % / 87.7 % | 3.76 %, 56,300 | 86.9 % / 85.7 % | 88.7 % / 90.3 % |
| 0.80 | 92.5 % / 83.9 % | 3.41 %, 51,100 | 93.4 % / 80.7 % | 91.4 % / 88.0 % |
| 0.90 | 94.3 % / 80.5 % | 3.20 %, 48,000 | 95.1 % / 76.4 % | 93.5 % / 85.7 % |

Real corrections are about 3.5 % of sheets (51,000-59,000 of 15 lakh: the floor of what a perfect check marks). With
the threshold chosen inside each fold, as in use: **86.9 % precision, 89.1 % recall** (443 of 497 sheets with a
correction marked, 67 without), design-weighted 84.5 % / 89.1 %; old 89.1 % / 87.5 %, fresh 84.3 % / 91.2 %. The
shipped module marks 280 of the 7,117 old sheets (3.93 %) and 230 of the 6,122 fresh ones (3.76 %); on the labelled
sheets those verdicts are in-sample, so the cross-validated numbers are the honest ones.

What it catches at 0.60 (out-of-fold, sheets holding each kind): hand-filled forms 149 of 152, written values 151 of
170, notes 109 of 123, circles 21 of 24, letters over print 38 of 48, strikes along the text 18 of 24. The 59 false
sheets: stray strokes 39, print or nothing 8, smudges 4, faint traces 3, ticks 3 (of 89 sheets with a tick: round 2
marked 12 ticks on the fresh set at 0.7), underlines 2; 30 old, 29 fresh.

For comparison, round 2's frozen module measured by WP-K on the fresh set (V2): 43.9 % / 98.5 % / 8.1 % marked at its
threshold 0.06, 82.9 % / 91.7 % / 4.0 % at 0.7; the check of that day there: 13.5 % / 92.7 % / 24.6 % marked.

**The cost of the half-resolution finder** (the speed below): the same second stage on the full-resolution finder v7
gives 85.1 % / 91.8 % at its rule threshold (0.44), 4.05 % marked: half resolution costs about 2.3 points of recall at
the balanced point (and, at the finder alone, about 2.5 points of the synthetic corrections, mostly faint pencil).

### Second-stage and finder variants (pooled nested cross-validation, V2, out-of-fold at the rule)

| | precision / recall at the rule | threshold |
| --- | --- | --- |
| **finder v9 (half), trees, real labels + changed-scan negatives (shipped)** | 85.9 % / 89.5 % | 0.60 |
| finder v7 (full resolution), same | 85.1 % / 91.8 % | 0.44 |
| finder v8 (half, fewer steps), cells spread as blocks | 87.0 % / 87.5 % | 0.62 |
| finder v8, cells spread linearly | 85.7 % / 88.1 % | 0.60 |
| finder v8 with cells at 0.3 (more candidates) | 87.0 % / 86.3 % | 0.60 |
| v9 + synthetic marks in the trees (weight 0.3) | 85.2 % / 88.1 % | 0.68 |
| v7 with the areas not looked at blanked (round 2's way) | 84.7 % / 91.1 % (nested) | |

### Synthetic (hold-out: H1 = WP-P's 1,260 + 420 small marks on 420 sheets with fonts and strokes I never used; H2 = 1,200
on 400 other sheets with real handwriting cut from other donors and other fonts)

| | P1 (finder v9): clear corrections | `"corrections"` at 0.60: clear corrections (ink / pencil) | twins marked |
| --- | --- | --- | --- |
| H1 | 95.8 % (round 2's v6: 97.8 %) | **65.3 %** (67.6 / 54.0) | P1 48 / 420, corrections 2 / 420 (0.5 %) |
| H2 | 94.5 % (97.6 %) | **52.8 %** (55.9 / 34.6) | P1 40 / 400, corrections 0 / 400 |

At the balanced point the second stage follows the owner's real corrections (mostly written values and filled
forms) and rejects much of what I drew: circles 97 %, boxes 92 %, words above or beside a value 93-94 % (H1), words in
a handwriting font 78 %, but strikes 45-50 %, letters over print 27-54 %, real handwritten words cut from other
sheets 30 % and **single letters 4-17 %**. The twins meet the 0.5 % target. Training the trees on these synthetic
marks too (weight 0.3) lowers the real recall at the rule (88.1 % against 89.5 %); not done.

### Robustness (the hold-out H2: 400 twins and 1,132 clear corrections, the scan changed before the check)

| change | twins marked: `"corrections"` / P1 | round 2 (v6): P1 twins |
| --- | --- | --- |
| none | 0 / 35 | 37 |
| scan x2 then cut | 1 / 36 | 36 |
| scan x0.8 | 0 / 33 | 33 |
| JPEG quality 75, standard tables | 1 / 43 | 38 |
| right-margin marks (scanner border, punch hole, edge shadow) | 0 / 35 | 36 |
| subject and school lines from another sheet | 0 / 93 | 52 |
| a skewed page's dark corner | 0 / 35 | 39 |
| a torn, jagged bottom edge + a staple | 9 / 46 | 118 |
| scan x0.65 | 3 / 41 | 101 |
| JPEG quality 50 | 6 / 51 | 61 |
| **black print offset 6-12 px against the red labels (round 3)** | **2 / 48** | 103 (corrections: 35) |

(Clear corrections found under `"corrections"` stay at 47-52 % in every row: the second stage's synthetic recall,
above.) The finder no longer depends on the old batches' resolution, JPEG noise, right margin or print registration
within these ranges; pasted print of other sheets raises P1's marks (seams) but not `"corrections"`.

### Cost

One thread unless said, the scan already decoded (JPEG decode left out: 6 ms on a P-core, 11 ms on an E-core), the
window's cut (`page_crop`) included; 23 November 2026, under the team's timing lock. Before = round 2's module (finder
v6 at full resolution), after = round 3's.

| step (median ms) | P-core, before | P-core, after | E-core, before | E-core, after |
| --- | --- | --- | --- | --- |
| the cut (`page_crop`, the caller's) | 3.0 | 3.0 | 6.0 | 6.0 |
| input planes (paper level, ink, resize) | 3.1 | 2.0 | 5.7 | 3.3 |
| the finder (`session.run`) | 11.6 | 2.7 | 29.6 | 6.6 |
| grouping the cells | 0.05 | 0.03 | 0.07 | 0.04 |
| coloured backstop | 2.5 | 2.3 | 3.9 | 3.7 |
| second stage (mean; only sheets with a candidate) | 0.6 | 0.4 | 0.9 | 0.9 |
| **the whole check, one process alone** | **20.0** | **9.7** | **46.7** | **20.7** |
| **8 processes side by side, one on each P-core** | 44.4 | **12.0** (p95 16.0) | | |
| **12 processes side by side, one on each E-core** | | | 119.8 | **25.8** (p95 35.0) |
| 8 processes x 2 threads on the 16 P logical processors (both threads of every P-core busy) | 107.1 | 23.6 | | |
| 6 processes x 2 threads on the 12 E-cores | | | 113.7 | 27.2 |
| 12 processes x 2 threads, not pinned (the runner's largest plan) | 153.5 | 36.2 | | |

`prepare` runs once per window and crop size (about 15 ms). The second stage runs on the sheets with a candidate (about
one in five). What is left: the cut and the coloured backstop are now half of the time on a core of its own; with both
threads of a P-core busy the check takes 24 ms, over the 20 ms asked for; the E-core and the one-process-per-core
numbers are within the limits.

## Shipping (what the release build must carry)

Files to swap for round 3 (from branch `wp-q`): `src/generic/correction_marks.py`, `src/generic/correction_stage2.py`,
`src/generic/models/correction_marks.onnx` and its size / SHA-256 line in `src/generic/models/MODELS.md` (the test
`test_model_files_match_models_md` checks it); `tests/test_correction_marks.py` goes with them. Nothing else changes:

- `src/generic/models/correction_marks.onnx` (56,547 bytes, v9): the build copies the whole `src/generic/models`
  folder and encrypts every `.onnx` (`licensing/tools/encrypt_models.py`; the name bound into the ciphertext is
  `correction_marks.onnx`); the module opens it through `model_assets.load_model_bytes`, plain from the source.
- `src/generic/correction_stage2.py`: the second stage's trees, the operating rule and its threshold, a generated
  Python module (80 KB of numbers); the build compiles it like every `src.generic` module.
- `tools/nuitka/release_build.check_payload` requires **seven** encrypted models (5 ICR, PP-OCR, this one): unchanged.
- `model_assets.validate_encrypted_models(group="correction")` checks it at a batch's preflight; the packaged self-test
  (`src/utils/self_test.py`) opens the model, marks a scribble under P1 and runs the second stage.
- Own model, own training data: no third-party notice (MODELS.md has its provenance).

## Integration (ADR-064)

`src/generic/correction.py`: `correction_prepare` returns `correction_marks.prepare(reference, shape, value_rects)`
and `correction_marks` returns `correction_marks.marks(...)`; only `marked` is used by the run, `where` is for the
drawer's Test. The window's picture must take what lies outside the page from `reference_full.jpg`, and the preflight
calls `validate_encrypted_models(group="correction")`. The barcodes passed as `ignore_rects` are now seen by the finder
(a mark counts by its part outside them); nothing changes for the caller. Changing the operating point is one number,
`THRESHOLD` in `correction_stage2.py` (the curve above gives its cost); write it through
`tools/correction_model/write_stage2.py`, not by hand, and measure again.

**Integrated for 2.5.0** (23 November 2026, branch `int-250`: `wp-q` 5e47a60 merged; not built). The two bodies of
`correction.py` call `correction_marks.prepare` and `correction_marks.marks(..., policy="corrections")`;
`SheetProcessor` calls `validate_encrypted_models(group="correction")` for a template with a window. `THRESHOLD` is
**0.7** for now, the owner's balanced point of round 2's curve (90 % precision at 86 % recall, V2; round 3's curve
above replaced that table), written through
`write_stage2.py`'s own formatting from the round-2 models (only that line changes); the next round brings its own
threshold with its three files (`correction_marks.py`, `correction_stage2.py`, `models/correction_marks.onnx`), so
it is a file swap. Checked through a private agent with the owner's migrated template (Handwriting Off):
- MBDL001 (2,727 JPG sheets, 2,726 straightened): `Correction` 1 on 53 sheets (152 with the rules before), and on
  every straightened sheet it equals the module's own verdict at 0.7 recomputed outside the run (a frozen copy of the
  three files, the run's own matrices); the sheet not straightened is blank. Every other column equals the run before
  the switch; two runs give the same files.
- 300 sheets of MBDL001, EBDL002 and EBDL004 as lossless twins, 60 of them turned upside down: the 60 are read
  turned, and every column (`Correction` included) equals the upright twins'.
- The bubble worker's time a sheet (MBDL001, `CRATOR_PROFILE`, 3 processes x 2 threads, the PC busy with another
  job): 115-119 ms before, 145-147 ms after (the record and the check: 33 -> 59-61 ms); the run 48-50 s -> 61-62 s.
  The check alone, paired sheet by sheet in one thread (the scan opened in colour, the window cut, the detector): on
  a P-core 22.8 -> 31.6 ms, on an E-core 38.1 -> 68.8 ms. The finder is slower on the small cores; office PCs
  should be timed before the release.

**Round 3, half resolution, swapped in** (23 November 2026, `int-250`): the five files of `wp-q` 31ac6d8
(`correction_marks.py` with `FINDER_SCALE` 2, `correction_stage2.py` with its own rule's `THRESHOLD` 0.60,
`models/correction_marks.onnx`, its `MODELS.md` line, `tests/test_correction_marks.py`), byte for byte; nothing else
changes. The owner's choice for 2.5.0: a sheet's Correction is AI's verdict on the sheets the local finder flags (any
mark), 0 on the others; when no AI is used (Offline only, no key, AI failing for a sheet) it is this check's answer
(WP-AI builds the AI side on a branch from `int-250`). On MBDL001 through private agents (Handwriting Off, two runs
each, alternating, the PC quiet): Correction 1 on 60 of 2,726 sheets (53 with round 2 at 0.7, 152 with the rules);
every other column the same; the whole run 32.8-33.4 s against 34.5-35.6 s before the switch and 39.0-39.2 s with
round 2; the bubble worker's record and check 20-21 ms a sheet against 23-24 and 33. The check alone in one thread:
16.2 ms on a P-core (18.5 before the switch, 25.6 round 2), 30.0 ms on an E-core (32.6, 52.0).

## Alternatives tried and not taken

- **Rules** (today's check, WP-P's prototype): 49-73 % of synthetic corrections.
- **The full-resolution finder** (v7, round 2's size): 2.3 points more recall at the balanced point, twice the time
  (over the speed limit on E-cores and under load). **A larger finder** (v5): over the budget already in round 1.
- **A patch CNN in the second stage** (round 2): 0-6 points of precision, an eighth model file. **The handwriting
  reader as a feature** (round 2): no gain, 10 ms a sheet with a candidate. **Synthetic marks in the trees**: lower
  real recall (rounds 2 and 3).
- **Rounds 1 and 2's operating points** (recall first: 97 % recall at about 57 % precision, 7 % of sheets marked):
  replaced by the owner's balanced rule.
- **Comparing with other sheets' print at run time**: not deterministic per sheet. **Reading the print (OCR)**:
  stopped by the owner. **AI**: never for printed details.

## Limits and next steps

- **Balanced, not the original targets**: about 86 % of marked sheets real and 89.5 % of corrections caught; 97 %
  recall costs precision below 50 % (the curve). Most misses are written values and notes the second stage scores
  low (19 written, 14 notes of 52 missed sheets), then letters over print and short strikes; most false alarms are
  stray strokes on or next to print.
- **Synthetic marks are found far less than real ones** at this point (53-65 %; single letters under 17 %): an
  isolated letter, a short strike or a letter over print on a real sheet is at risk. More labelled real marks of those
  kinds are the most promising next step.
- **Speed**: within the limits on one process per core and on E-cores; 24 ms with both threads of every P-core busy.
  The remaining cost is the cut (3 ms, the caller's `page_crop`) and the coloured backstop (2.3 ms).
- Changed scans not trained for still raise P1's marks (a jagged dark edge, JPEG quality 50: 11-13 % of clean sheets)
  but not the default policy's (under 2.3 %).
- Trained and measured on one sheet design (the owner's) and eleven batches; another design needs its own measurement.
  Faint pencil paler than about grey 205 on paper 240 is below the ink floor; the half-resolution finder misses faint
  pencil more often than the full one.

## History

- Round 1 (22 November): finder v4, two tree models on synthetic marks and sheet labels; on WP-L's half 2 (used once):
  64.6 % / 84.9 % (V1), 73.2 % / 85.0 % (V2), marking 5.17 %.
- Round 2 (23 November, early): finder v6 (robust to edges, resolution, JPEG), one tree model on WP-L's mark-by-mark
  labels, the recall-first rule (threshold 0.06): nested CV 56.8 % / 96.1 % (V2) on the old sheets; on the fresh set
  (WP-K) 43.9 % / 98.5 %.
