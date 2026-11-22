---
type: decision
status: proposed
platforms: [windows]
last_verified: 2026-11-22
tags: [crator, decision/adr, printed-details, correction, model, silverzone]
---

# ADR-065: Correction check: what counts as writing and how it is found

- Status: built and measured in source on 22 November 2026 (branch `wp-q`, on `launch` = published 2.4.0). The
  correction window of ADR-064 (`src/generic/correction.py`: `correction_marks`, `correction_prepare`) calls this
  module; until that integration the run still uses `printed_check.marks`. SilverZone only: the printed-details
  check is SilverZone-only, so this is not in `Update_this.md`. **The measured accuracy does not reach the targets set
  for it** (see Measured); the owner decides between the policies with those numbers.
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
just to check and find nothing; 2 lakh sheets is a lot to open." The task master's definition from those words:

- a correction (marked): handwritten letters or digits anywhere in the window (a value written beside, above, below or
  in place of a printed detail, or a note); a line or cross through printed text; letters or digits written over
  printed ones; a circle or box drawn round a printed detail;
- not a correction: a tick; an underline with nothing written; a stray line, dot or scratch that does not touch printed
  text; smudges, folds, bleed-through, scanner streaks; faint pencil traces that are not letters; print taken for
  writing.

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
2. **The finder** (`models/correction_marks.onnx`, 12,697 weights, onnxruntime CPU, one thread, one session per
   process shared by threads): a small fully convolutional net; for every 4 x 4 pixel cell, the chance that it holds
   writing (pen or pencil, any colour) rather than print, paper or scanner noise. Cells at `CELL_CHANCE` = 0.5 or more
   are grouped into marks (pieces along a line joined: a black line through black print is seen only between the
   letters). A coloured-ink backstop adds red ink where the template picture has no print and blue, violet or green
   ink anywhere, away from this sheet's black ink. Under `"P1"` a mark of the size floor counts.
3. **The second stage** (policy `"corrections"`): for each mark of the size floor, 36 features (size, stroke, shape,
   Hu moments, colour, darkness, and against this sheet's printed text: on it, through the middle of its line, below,
   above, enclosing it, how many printed letters it crosses) and two boosted-tree models over them (the generated
   module `correction_stage2.py`, no model file, no new dependency) whose chances are averaged; a mark is a correction
   at 0.20 or more.
4. `marked` = any mark counts; `where` = the counted marks' rectangles (relative to the crop) for the drawer's Test.

The answer depends on the sheet alone: no state between sheets, the same crop gives the same answer in any batch and
order (checked by the tests; the module's verdicts equal the measurement's on all 7,117 sheets).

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
  often. Three rounds (v3, v4 from v3, v5 larger); v4 is shipped: v5 measured 25 ms a sheet on a P-core.
- The second stage: model A on real labels only (WP-L's blind labels of half of a stratified sample of the owner's
  sheets, 693 sheets, and my own eye labels of 96 random marked sheets); model B on the synthetic marks of 1,099 sheets
  (labelled by the definition) plus the real labels weighted 10 times. The threshold was chosen by 5-fold
  cross-validation by sheet inside that half.

## Measured

Two kinds of evidence: synthetic marks on real clean sheets (exact truth, but my marks), and the owner's real sheets
labelled blind by WP-L (four labellers, calibration agreement 92-100 % on C vs N, re-label 59 / 60). The real labels
are the target: of the marked sheets at least 90 % hold a real correction, of the sheets with a real correction at
least 97 % are marked; synthetic clear corrections at least 98 %; twins' false alarms at most 0.5 %.

### Real sheets: WP-L half 2 (692 sheets, used once, after the model and threshold were frozen)

| Detector | C-correction + C-filled: precision / recall | any C: precision / recall | sheets marked (of 7,117) |
| --- | --- | --- | --- |
| `"corrections"` (shipped default) | 64.6 % / 84.9 % | 73.2 % / 85.0 % | 368 = 5.17 % |
| `"P1"` any mark (same finder) | 31.9 % / 99.4 % | 36.2 % / 99.4 % | 973 = 13.7 % |
| the check of that day (`printed_check`) | 64.4 % / 78.6 % | 73.2 % / 78.9 % | 364 = 5.1 % |

Without the 47 half-2 sheets I had labelled myself: 63.6 % / 83.8 % and 72.2 % / 84.4 %. Of the 209 half-2 sheets the
default marks: corrections 101, filled by hand 34, other handwriting 18, stray marks 40, print or nothing 11,
smudges 5. It misses 24 of 125 C-correction sheets, mostly faint or thin lines crossing printed letters (WP-L's
convention counts a line through printed text as a correction; such a line looks like the stray lines that are not)
and 3 of 21 notes; it catches all 34 hand-filled forms. Its false alarms: stray strokes (35 of 199 N-stray sheets),
specks or print (11 of 244 N-nothing), smudges 5 of 36, ticks 2 of 3, underlines 2 of 4.

Workload: WP-L's random sample puts real corrections at about 4.2 % (C-correction + C-filled) to 4.7 % (any C) of
sheets, so even a perfect detector marks about that much. The default marks 5.17 % (MBDL001 3.5 %, EBDL002 5.1 %,
EBDL004 7.1 %): about 77,600 of 15 lakh sheets to open, against a floor of about 63,000-70,000; estimated over all
sheets with the sample design it catches about 78 % of the real corrections (the random stratum holds one C sheet,
weighted by its sampling fraction). P1 marks 13.7 % (about 2.05 lakh of 15 lakh) and catches 99.4 %.

### Synthetic (hold-out: H1 = WP-P's 1,260 + 420 small marks on 420 sheets with fonts and strokes I never used; H2 = 1,200
on 400 other sheets with real handwriting cut from other donors and other fonts)

| | P1: clear corrections (ink / HB pencil) | `"corrections"`: clear corrections (ink / pencil) | twins marked |
| --- | --- | --- | --- |
| H1 | 97.7 % (97.7 / 97.5) | 93 % (94.0 / 89.6) | P1 37 / 420, corrections 7 / 420 |
| H2 | 97.5 % (97.6 / 97.3) | 88 % (89.2 / 83.5) | P1 39 / 400, corrections 6 / 400 |

The check of that day: H1 49.0 %, H2 52.1 %. Under P1, black pens are the weakest (H1: black ballpoint 95.7 %, black
gel 93.6 %; blue and red 99-100 %); by field 94.7-99.4 %. Under `"corrections"` the weakest kinds are single letters
(65-67 %) and real handwritten words (77 %); 61-64 % of the synthetic ticks, underlines and stray lines (not
corrections) are marked: the second stage follows the real labels more than my synthetic ones. The twins' marks were
looked at by eye (v4, P1): of 76 marked twins 17 are print taken for writing (2.1 % of 820), 5 smudges, the rest real
faint marks on the original scans that the check of that day missed.

### Cost

One thread, 400 real sheets, two repeats, under the team's timing lock (22 November 2026, 23:00), the scan already
decoded (JPEG decode left out: 6 ms on a P-core, 12 ms on an E-core), the window's cut (`page_crop`, 3.0 ms) included:

| | `"corrections"` median / p95 | `"P1"` median / p95 |
| --- | --- | --- |
| a P-core (logical processor 4) | 19.2-19.4 ms / 22.5-22.9 ms | 19.0-19.1 ms / 20.5-20.6 ms |
| an E-core (logical processor 20) | 44.7-49.4 ms / 61-65 ms | 45.8-46.3 ms / 60-62 ms |

The finder is about 10 ms of it on a P-core, the input planes 3 ms, the coloured backstop 2 ms; the second stage runs
only on sheets with a candidate (about one in three) and adds about 0.3 ms a mark. An unpinned single thread lands on
either kind of core: 25-27 ms was measured unpinned on a busy PC. The larger v5 finder measured 25.1 ms on a P-core
and 55 ms on an E-core, over the 25 ms budget, and is not shipped. Office PCs with slower cores will be slower again.

### Barcodes

The three barcode zones inside the window are areas not looked at (ADR-064 adds every zone overlapping the window),
so writing on the paper-type barcode is not seen. Half of the finder's training pictures look at the barcodes. On the
820 twins of H1 and H2 checked with the barcodes looked at: `"corrections"` marks the same 13 twins as with them
left out (no new false alarm); `"P1"` marks 5 more (0.6 %). Whether the barcodes stay left out is the task master's
call; nothing in this module changes with it (the caller passes the areas not looked at).

## Shipping (what the release build must carry)

- `src/generic/models/correction_marks.onnx` (56,547 bytes), listed in `MODELS.md` with its SHA-256 (the test
  `test_model_files_match_models_md` checks it). The build copies the whole `src/generic/models` folder and encrypts
  every `.onnx` (`licensing/tools/encrypt_models.py`; the name bound into the ciphertext is `correction_marks.onnx`);
  the module opens it through `model_assets.load_model_bytes`, plain from the source.
- `src/generic/correction_stage2.py`: the second stage's trees, a generated Python module (160 KB of numbers); the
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
worker's may differ by a few pixels (the finder was trained with the picture shifted up to 4 px).

## Alternatives tried and not taken

- **Rules** (today's check, WP-P's prototype): 49-73 % of synthetic corrections.
- **A larger finder** (v5, 21,553 weights): the same recall, 25 ms on a P-core: over the budget.
- **A second-stage CNN over each mark's patch** (synthetic + real labels, 5-fold CV): 57 % precision at 85 % recall,
  no better than the trees; not shipped (a second model file for nothing).
- **One boosted-tree model on synthetic marks only**: 52 % precision at 84 % recall on half 1 (CV).
- **Comparing with other sheets' print at run time**: not deterministic per sheet. **Reading the print (OCR)**:
  stopped by the owner. **AI**: never for printed details.

## Limits

- The real targets are not reached: about 65-73 % precision and 85 % recall under `"corrections"`; 99.4 % recall at
  32-36 % precision under P1. The gap is in lines: a faint line through printed letters is a correction by the
  labelling convention, a stray line touching a letter is not; the finder sees both, the second stage cannot tell
  them apart well enough from 155 + 180 labelled real corrections.
- Synthetic marks are not the owner's real marks: the second stage trusts the real labels, and marks 61-64 % of my
  synthetic ticks and underlines.
- Trained and measured on one sheet design (the owner's) and three batches; another design needs its own
  measurement. Faint pencil paler than about grey 205 on paper 240 is below the ink floor.
- The finder takes print for writing on about 2 % of clean sheets (bold letters, digits of the codes above the
  barcodes, a regular-weight school line); under `"corrections"` most of those are dropped (the twins: 13 of 820).
