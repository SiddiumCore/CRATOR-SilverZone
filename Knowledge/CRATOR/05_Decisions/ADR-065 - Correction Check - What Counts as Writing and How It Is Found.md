---
type: decision
status: proposed
platforms: [windows]
last_verified: 2026-11-23
tags: [crator, decision/adr, printed-details, correction, model, silverzone]
---

# ADR-065: Correction check: what counts as writing and how it is found

- Status: built and measured in source on 22-23 November 2026 (branch `wp-q`, on `launch` = published 2.4.0), round 2
  of 23 November. The correction window of ADR-064 (`src/generic/correction.py`: `correction_marks`,
  `correction_prepare`) calls this module; until that integration the run still uses `printed_check.marks`.
  SilverZone only: the printed-details check is SilverZone-only, so this is not in `Update_this.md`. **The measured
  accuracy does not reach the targets set for it** (90 % of marked sheets holding a correction at 97 % of corrections
  caught): at 97 % it is about 57 % (see Measured, with the whole curve); the owner chooses the operating point.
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
(tightened for lines on 23 November):

- a correction (marked): handwritten letters or digits anywhere in the window (a value written beside, above, below or
  in place of a printed detail, or a note); a line drawn through printed text roughly along the text line (within
  about 30 degrees of it) that crosses at least two characters, or most of a 1-3 character value, or an X over a
  value; letters or digits written over printed ones, or a printed character inked out; a circle or box drawn round a
  printed detail;
- not a correction: a tick; an underline with nothing written; a stray line, dot or scratch, also one that touches or
  crosses one letter of a longer word steeply or at its edge, starts or ends at a letter, or is a short tail;
  smudges, folds, bleed-through, scanner streaks and borders; faint pencil traces that are not letters; print taken
  for writing.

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
2. **The finder** (`models/correction_marks.onnx`, v6, 12,697 weights, onnxruntime CPU, one thread, one session per
   process shared by threads): a small fully convolutional net; for every 4 x 4 pixel cell, the chance that it holds
   writing (pen or pencil, any colour) rather than print, paper, scanner noise or the scan's edges. Cells at
   `CELL_CHANCE` = 0.5 or more are grouped into marks (pieces along a line joined: a black line through black print is
   seen only between the letters). A coloured-ink backstop adds red ink where the template picture has no print and
   blue, violet or green ink anywhere, away from this sheet's black ink. Under `"P1"` a mark of the size floor counts.
3. **The second stage** (policy `"corrections"`): for each mark of the size floor, 45 features (`FEATURES`: size,
   stroke, shape, Hu moments, colour, darkness, its ink and stroke against the print beside it; against this sheet's
   printed text: on it, through the middle of its line, below, above, enclosing it, how many printed letters it
   touches and crosses, whether it ends at a letter, how much of the printed row it spans; the gap to the print boxes;
   the gap to the window's edges and how far it runs along one) and boosted trees over them (200 trees of depth 3, the
   generated module `correction_stage2.py`, no model file, no new dependency); a mark is a correction at a chance of
   `THRESHOLD` = 0.06 or more (chosen by the rule fixed before measuring: the highest threshold whose cross-validated
   recall reaches 97 %).
4. `marked` = any mark counts; `where` = the counted marks' rectangles (relative to the crop) for the drawer's Test.

The answer depends on the sheet alone: no state between sheets, the same crop gives the same answer in any batch and
order (checked by the tests; the module's verdicts were rerun on all 7,117 sheets).

### What it was trained on (and what is not in the repository)

The owner's own scans, which stay on his PC; **nothing of them is in this repository** (no crops, no lists of sheet
names, no images; the tests draw their pictures from scratch). Only the weights and the trees are here. Scripts:
`tools/correction_model/` (README: inputs, steps, seed, versions).

- The finder: 3,966 clean windows of MBDL001, EBDL002 and EBDL004 (not marked by the check of that day nor by WP-P's
  prototype; sheets where an earlier model found writing off the print left out), with synthetic marks drawn on the
  scan and saved again with the scanner's own JPEG tables: strikes, underlines, circles, ticks, crosses, scribbles,
  letters written over, words and letters (handwriting fonts and real handwriting cut from the boxes at the bottom of
  400 other sheets), real answer-grid marks, stray lines, curves; blue / black ballpoint, blue / black gel, red,
  green, violet, HB and light pencil; dots under the size floor labelled not writing; "fixed print" put on the crop
  and the template picture together; scanner streaks; print letters an earlier model took for writing shown more
  often. v6 (round 2, from v4, 12,000 steps) adds scans changed in ways these batches do not show, all labelled not
  writing: a dark scanner border, the lid beyond the paper's edge, a punch hole or an edge shadow at any of the
  window's edges; the scan saved again by another JPEG encoder (quality 45-95, 4:2:0 or 4:4:4); the scan at another
  resolution (x0.6-0.95, x2); more streaks.
- The second stage: WP-L's labels of 1,385 of the owner's sheets (a stratified sample: all 973 sheets the any-mark
  finder v4 marks, the 12 more that the check of that day marks, 400 random others), first by sheet, then **mark by
  mark**: every candidate mark of every sheet with a correction or with a mark on or near print outlined, numbered
  and given a kind (four helpers, calibration agreement 97-100 % on correction or not, 94-99 % on the kind). A
  candidate takes its mark's kind; every candidate of a sheet without a correction is not one. Added: 90 candidates
  that the changed scans above make on 800 clean training sheets (not corrections). The shipped model is fitted on
  all of it for the owner's definition (any correction, notes included: "V2" below).

## Measured

The real labels are the target: of the marked sheets at least 90 % hold a real correction, of the sheets with a real
correction at least 97 % are marked; synthetic clear corrections at least 98 %; twins' false alarms at most 0.5 %.
Two variants of the truth: **V1** = a correction of a detail (C-correction and C-filled sheets; notes not counted),
**V2** = any correction (notes too: the owner's definition). Every second-stage number on real sheets below is
**nested 5-fold cross-validation** over all 1,385 labelled sheets (outer folds by sheet, stratified by batch; inside
each, 5 more folds choose the threshold by the rule above; the model fitted on the outer training part only), with
the finder v6; a final measurement on fresh sheets is to be made by WP-K on the frozen model.

### Real sheets: the whole precision / recall curve

Out-of-fold sheet scores of the nested cross-validation. "All sheets" estimates precision and recall over every
aligned sheet with the sample design (each labelled sheet weighted by its stratum's size over its labelled count)
and gives the share of all 7,117 sheets that would be marked, and that share of 15 lakh sheets. Real corrections are
3.9 % of sheets (V2; 3.4 % V1): about 59,000 (51,000) of 15 lakh, the floor of what a perfect check marks. None of the
400 random sheets outside the finder's marks held a correction (95 % upper bound: 0.75 % of those 6,132 sheets).

| threshold | V2: precision / recall (labelled) | V2 all sheets: precision, marked, at 15 lakh | V1: precision / recall (labelled) | V1 all sheets: precision, marked, at 15 lakh |
| --- | --- | --- | --- | --- |
| 0.02 | 45.5 % / 98.6 % | 42.5 %, 9.12 %, 136,800 | 39.7 % / 98.8 % | 37.1 %, 9.06 %, 135,900 |
| 0.04 | 52.8 % / 97.5 % | 48.8 %, 7.87 %, 118,000 | | |
| **0.06 (round 2's rule)** | **57.0 % / 97.1 %** | **52.3 %, 7.31 %, 109,600** | | |
| 0.10 | 65.0 % / 95.7 % | 65.0 %, 5.79 %, 86,800 | 58.5 % / 96.3 % | 56.5 %, 5.79 %, 86,900 |
| 0.20 | 75.1 % / 95.0 % | 75.1 %, 4.97 %, 74,600 | 67.8 % / 95.0 % | 67.8 %, 4.76 %, 71,400 |
| 0.30 | 80.4 % / 93.6 % | 80.4 %, 4.58 %, 68,700 | 73.3 % / 93.0 % | 73.3 %, 4.31 %, 64,700 |
| 0.50 | 85.9 % / 89.3 % | 85.9 %, 4.09 %, 61,300 | 80.0 % / 86.0 % | 80.0 %, 3.65 %, 54,800 |
| 0.70 | 90.2 % / 85.7 % | 90.2 %, 3.74 %, 56,100 | 84.7 % / 82.6 % | 84.7 %, 3.32 %, 49,700 |
| 0.90 | 95.8 % / 81.8 % | 95.8 %, 3.36 %, 50,400 | 89.1 % / 70.7 % | 89.1 %, 2.70 %, 40,500 |

(V1 is a second model fitted on V1's labels, measured the same way; at 0.05 it is 49.7 % / 97.5 %.) With the
threshold chosen inside each fold by the rule, as it would be in use: **V2 56.8 % precision, 96.1 % recall** (269 of
280 sheets with a correction marked, 205 sheets without one marked); **V1 50.1 % / 97.1 %** (235 of 242; 234). The
choice of threshold inside a fold moves those two numbers by a few points between runs; the curve above is the
stable picture. The shipped threshold, 0.06, comes from the same rule over all 1,385 sheets.

The check of that day (`printed_check`, never fitted to these labels): V2 67.3 % / 87.5 %, V1 58.8 % / 88.4 %, marks
5.11 % of sheets (about 76,700 of 15 lakh). At the same recall (threshold 0.5) the new check marks 4.09 % with 85.9 %
precision. The shipped module marks 460 of the 7,117 sheets (6.46 %: MBDL001 5.2 %, EBDL002 6.5 %, EBDL004 7.9 %;
about 97,000 of 15 lakh); on the labelled sheets those verdicts are in-sample (the model was fitted on them), so the
cross-validated numbers above are the honest ones.

What it catches and misses at 0.06 (out-of-fold, sheets holding each kind of correction): written values 125 of
127, hand-filled forms 72 of 72, circles 15 of 15, letters over print 32 of 33, notes 41 of 43, strikes along the
text 13 of 16. The 205 V2 false alarms: stray lines and strokes 127 sheets (64 of them on print, 43 next to it),
print or nothing 27 (print near the window's edge, bold print), smudges and stains 26, underlines 7, faint traces 7,
ticks 6, print 5. Most false alarms are the boundary of the definition: a stray stroke touching a letter against a
short strike through letters.

### Second-stage variants (same nested cross-validation, V1 / V2)

| | nested precision / recall | precision near 97.5 % recall (out-of-fold) |
| --- | --- | --- |
| **trees, real mark labels + changed-scan negatives (shipped)** | 50.1 / 97.1 %, 56.8 / 96.1 % | 49.7 %, 55.4 % |
| trees, real mark labels only | 53.5 / 97.1 %, 60.9 / 96.8 % | 50.2 %, 56.3 % |
| trees + synthetic marks (weight 0.2) + changed-scan negatives | 50.6 / 96.7 %, 52.9 / 97.1 % | 46.6 %, 43.5 % (at 99 %) |
| trees + the handwriting reader's features (below) | 51.8 / 96.7 %, 53.3 / 96.1 % | 51.4 %, 56.6 % (at 96.4 %) |
| a patch CNN averaged with the trees | 57.9 / 96.7 %, 62.3 / 96.8 % | 56.2 %, 57.7 % (at 97.1 %) |
| trees on the v4 finder's marks, without the edge, box and print-contrast features | 51.3 / 97.5 %, 56.3 / 95.7 % | 48.7 %, 54.3 % |

The CNN gains about 6 points of precision for V1 and 0-3 for V2 at the same recall and would be a second model file
(an eighth encrypted model): not shipped. Synthetic marks in the training hurt the real precision. The changed-scan
negatives cost nothing on the real sheets and are what the robustness below needs.

**The handwriting reader as a feature** (the task master's experiment, not in the module): the app's offline reader
(`handwriting_local`, PP-OCRv6 small, the contact box's) on each candidate's own ink (its pixels on white, one line,
letters and digits), giving how many characters it reads, their mean and lowest probability and their density. No
gain in the cross-validation (the curve moves by at most 2 points either way); cost, one thread under the timing
lock: 79 of 600 random sheets have a candidate (2.1 marks each); 9.7 ms median, 91.5 ms p95 per such sheet on a
P-core (25 / 243 ms on an E-core), 2.8 ms a sheet on average (7.3 ms). Not used.

### Synthetic (hold-out: H1 = WP-P's 1,260 + 420 small marks on 420 sheets with fonts and strokes I never used; H2 = 1,200
on 400 other sheets with real handwriting cut from other donors and other fonts)

| | P1: clear corrections (ink / HB pencil) | `"corrections"`: clear corrections (ink / pencil) | twins marked |
| --- | --- | --- | --- |
| H1 | 97.8 % (98.0 / 97.1) | 92.2 % (93.1 / 87.7) | P1 35 / 420, corrections 15 / 420 (3.6 %) |
| H2 | 97.6 % (97.6 / 97.9) | 88.8 % (90.5 / 79.5) | P1 37 / 400, corrections 9 / 400 (2.2 %) |

Under `"corrections"` by kind (H1 / H2): circles 100 / 99 %, scribbles 99 / 99 %, strikes 98 / 93 %, letters over
print 95 % / 93 % (font) and 80 % (real handwriting), words above or beside 100 % (H1), words 95 % (font) and 92 % (real
handwriting, round 1: 77 %) (H2); **single letters remain weak: 44 % (H1), 64 % (font) and 53 % (real) (H2)** (round 1:
65-67 %). By field 81-95 %; the school line (81 % on H2) and the names (84 %) are the weakest. The synthetic marks
that are not corrections are mostly marked (85 %: ticks 85-95 %, underlines 69-81 %, stray lines 78-97 %): at a
threshold set for 97 % recall on real sheets the second stage keeps nearly every mark near the print. Under P1 the
finder v6 equals v4 (H1 97.8 % against 97.7 %, H2 97.6 % against 97.5 %; twins 35 and 37 against 37 and 39).

### Robustness (the hold-out H2: 400 twins and 1,132 clear corrections, the scan changed before the check)

| change | twins marked: `"corrections"` / P1 | corrections found: `"corrections"` / P1 | round 1 (v4): twins marked |
| --- | --- | --- | --- |
| none | 9 / 37 | 87.8 % / 97.6 % | 6 / 41 |
| scan x2 then cut | 8 / 36 | 87.5 % / 96.2 % | 4 / 41 |
| scan x0.8 (lower resolution) | 10 / 33 | 83.7 % / 96.7 % | 16 / 150 |
| JPEG quality 75, standard tables | 10 / 38 | 86.9 % / 97.3 % | 6 / 74 |
| right-margin marks (scanner border, punch hole, edge shadow) | 9 / 36 | 87.5 % / 97.2 % | 307 / 357 |
| subject and school lines from another sheet | 11 / 52 | 72.1 % / 82.1 % | 4 / 57 |
| *not trained for:* a skewed page's dark corner | 11 / 39 | 87.6 % / 97.3 % | |
| *not trained for:* a torn, jagged bottom edge + a staple | 46 / 118 | 88.7 % / 97.3 % | |
| *not trained for:* scan x0.65 | 45 / 101 | 82.5 % / 97.2 % | |
| *not trained for:* JPEG quality 50 | 19 / 61 | 86.7 % / 98.0 % | |

(The "swap" recall drop is the test erasing marks drawn on those lines, not a loss.) Round 1's finder had learned the
three batches' resolution, JPEG noise and empty right margin; v6 does not depend on them within the trained range. It
still takes a jagged dark band along an edge (the staple alone: 9 / 37, as with no change) and scans below about 0.7
of the resolution for writing. The window of the owner's sheets is inside the page at the top and bottom, so a torn
edge can only reach its left and right sides there; scans at 150 dpi are 1.0.

### Cost

One thread, 400 real sheets, two repeats, under the team's timing lock (23 November 2026), the scan already decoded
(JPEG decode left out: 5.9 ms on a P-core, 10.8 ms on an E-core), the window's cut (`page_crop`, 3.0 ms) included:

| | `"corrections"` median / p95 | `"P1"` median / p95 |
| --- | --- | --- |
| a P-core (logical processor 4) | 19.4-20.0 ms / 23.1-24.2 ms | 19.1-19.5 ms / 21.1-24.9 ms |
| an E-core (logical processor 20) | 41.6-43.5 ms / 59-68 ms | 41.5-41.6 ms / 56-57 ms |

The finder is about 10 ms of it on a P-core (v6 has v4's size), the input planes 3 ms, the coloured backstop 2 ms;
the second stage runs only on sheets with a candidate and adds well under a millisecond a mark. An unpinned single
thread lands on either kind of core; office PCs with slower cores will be slower again.

## Shipping (what the release build must carry)

- `src/generic/models/correction_marks.onnx` (56,547 bytes, v6), listed in `MODELS.md` with its SHA-256 (the test
  `test_model_files_match_models_md` checks it). The build copies the whole `src/generic/models` folder and encrypts
  every `.onnx` (`licensing/tools/encrypt_models.py`; the name bound into the ciphertext is `correction_marks.onnx`);
  the module opens it through `model_assets.load_model_bytes`, plain from the source.
- `src/generic/correction_stage2.py`: the second stage's trees, a generated Python module (78 KB of numbers); the
  build compiles it like every `src.generic` module (`PACKAGED_MODULES` picks it up).
- `tools/nuitka/release_build.check_payload` requires **seven** encrypted models (5 ICR, PP-OCR, this one); so do the
  macOS builder, its self-test and their test.
- `model_assets.validate_encrypted_models(group="correction")` checks it at a batch's preflight (the run calls it when
  the template has a correction window: ADR-064's integration); the `icr` group is now `icr_*.onnx.enc` only.
- The packaged self-test (`src/utils/self_test.py`, agent and runner) opens the model, marks a scribble under P1 and
  runs the second stage (`check_correction_marks`).
- Own model, own training data: no third-party notice (MODELS.md has its provenance).

## Integration (ADR-064)

`src/generic/correction.py`: `correction_prepare` returns `correction_marks.prepare(reference, shape, value_rects)`
and `correction_marks` returns `correction_marks.marks(...)`; only `marked` is used by the run, `where` is for the
drawer's Test. The window's picture must take what lies outside the page from `reference_full.jpg` (the dot at the
top right of the owner's sheets is print only if the picture has it), and the preflight calls
`validate_encrypted_models(group="correction")`. Measured with the handwriting aligner's matrices; the bubble
worker's may differ by a few pixels (the finder was trained with the picture shifted up to 4 px). Changing the
operating point is one number, `THRESHOLD` in `correction_stage2.py` (the curve above gives its cost); write it
through `tools/correction_model/write_stage2.py`, not by hand, and measure again.

**Integrated for 2.5.0** (23 November 2026, branch `int-250`: `wp-q` 5e47a60 merged; not built). The two bodies of
`correction.py` call `correction_marks.prepare` and `correction_marks.marks(..., policy="corrections")`;
`SheetProcessor` calls `validate_encrypted_models(group="correction")` for a template with a window. `THRESHOLD` is
**0.7** for now, the owner's balanced point of the curve above (90 % precision at 86 % recall, V2), written through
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
- **A larger finder** (v5, 21,553 weights): the same recall, 25 ms on a P-core: over the budget.
- **A patch CNN in the second stage**: see the variants table (a second model file for 0-6 points).
- **Synthetic marks, or the handwriting reader, in the second stage**: no gain on the real sheets (tables above).
- **Round 1's second stage** (two tree models on synthetic marks and sheet labels; WP-L's half 2 used once): 64.6 %
  precision at 84.9 % recall (V1), 73.2 % at 85.0 % (V2), marking 5.17 % of sheets; replaced because the per-mark
  labels and the tightened line rule describe the owner's definition better and the round-2 curve dominates it.
- **Comparing with other sheets' print at run time**: not deterministic per sheet. **Reading the print (OCR)**:
  stopped by the owner. **AI**: never for printed details.

## Limits and next steps

- **The real targets are not reached.** At 97 % recall about 57 % of the marked sheets hold a correction (about 7.3 %
  of all sheets, 1.1 lakh of 15 lakh, against a floor of about 59,000); 90 % precision is reached only at about 86 %
  recall. The gap is the boundary between a short strike through printed letters and a stray stroke touching them,
  and between faint writing and faint traces: 127 of the 205 false alarms are stray strokes, most of them on or next
  to print. More labelled real marks of exactly that boundary (strikes and strays on print) are the most promising
  next step; then a second stage that sees the mark's pixels (the CNN gained up to 6 points) if a model file is
  acceptable.
- Single synthetic letters are found less than half the time under `"corrections"` (real single letters are rare in
  the labels; the real written values are found at 98 %).
- The changed scans not trained for (a jagged dark edge, resolution below about 0.7, JPEG quality 50) mark 5-11 % of
  clean sheets; a batch scanned differently should be measured before it is run.
- The recall estimate over all sheets rests on 400 random sheets without a candidate holding none (upper bound
  above); WP-K's fresh-sheet measurement is the check of both numbers.
- Trained and measured on one sheet design (the owner's) and three batches; another design needs its own
  measurement. Faint pencil paler than about grey 205 on paper 240 is below the ink floor.
