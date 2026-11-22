# CRATOR ICR models

Two engines read handwriting:

| Engine | Code | Runs where | Model files |
| --- | --- | --- | --- |
| Boxed characters (one character per printed box) | `src/generic/icr.py` (`BoxedIcr`) | inside the OMR sheet worker threads, OpenCV `cv2.dnn` | `icr_digits.onnx` + `icr_digits_b.onnx` (digits: two-model ensemble), `icr_letters.onnx`, `icr_alnum.onnx` |
| Class box (one box read whole: 4, 04, 4th, IV, 4A -> 4) | `src/generic/icr.py` (`BoxedIcr.read_class`) | inside the OMR sheet worker threads, OpenCV `cv2.dnn` | `icr_class.onnx` |
| Free-text handwriting (names, phone numbers, e-mails, usernames) | `src/generic/handwriting_local.py` (`LocalTextReader`) | a separate process, `onnxruntime` (1 intra-op thread) | `ppocr/PP-OCRv6_small_rec.onnx` + `ppocr/PP-OCRv6_small_rec.dict.txt` |
| Correction check (was anything written on the printed details? SilverZone, ADR-065) | `src/generic/correction_marks.py` | the OMR sheet worker, `onnxruntime` (1 intra-op thread, one session per process) | `correction_marks.onnx` |

## Files and SHA-256

The test `tests/test_icr_boxed.py::test_model_files_match_models_md` checks every
`.onnx` / `.txt` file in this folder against this table.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `correction_marks.onnx` | 56,547 | `a24130da97464a4e98058ea947df3147e0dd66f4ddd92e202ab72458e7b0459c` |
| `icr_alnum.onnx` | 1,372,058 | `4f8e4397f7cf4291540a8e05db117a9f0fd55b5d5a4c8b550668e200cd9c636a` |
| `icr_class.onnx` | 875,072 | `e618d3698c00963b9aed68f3678b12141d014c564d24014712ed30b78499481f` |
| `icr_digits.onnx` | 1,358,638 | `2d5df1a410e79be2b5435a2224c19ae6ede1b54adef7c1e8870b38543788feb4` |
| `icr_digits_b.onnx` | 1,358,639 | `05c2fab1012d530d4be2267072ab0e52352239d8fe5601bd2a2c76179716dc8e` |
| `icr_letters.onnx` | 1,366,894 | `035a1f0948f32d81bcc976e1d121cf358563c72467d3dbee23da6334ee90ba1e` |
| `ppocr/PP-OCRv6_small_rec.dict.txt` | 74,947 | `b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d` |
| `ppocr/PP-OCRv6_small_rec.onnx` | 21,159,378 | `5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634` |

Total size about 27.6 MB.

## Boxed-character CNNs (`icr_*.onnx`)

* **Provenance:** trained for CRATOR by `src/tools/train_icr.py` (reproducible:
  `python -m src.tools.train_icr --model digits|letters|alnum`). Weights are
  original to this project. Their sale remains subject to the training-term review below.
* **Architecture ("Slim-PF", 339,410 params, 1.36 MB):** 28x28 gray input
  (white ink on black, MNIST-style) -> conv3x3(24)+BN+ReLU -> maxpool -> conv(24)
  -> conv(48) -> maxpool -> conv(48) -> FC 128 -> dropout -> FC (10 / 26 / 36).
  Only Conv/BN/ReLU/MaxPool/Flatten/Gemm, exported with
  `torch.onnx.export(dynamo=False, opset_version=13)` so `cv2.dnn` loads it.
  Output = logits; softmax is applied in numpy. Input blob `N x 1 x 28 x 28`
  float32 in [0, 1].
* **Classes:** digits `0-9`; letters `A-Z` (upper case); alnum `0-9A-Z` (in that order).
* **Training data:**
  * MNIST (LeCun, Cortes & Burges; torchvision S3 mirror
    `ossci-datasets.s3.amazonaws.com/mnist`) -
    train split, digits and alnum models.
  * EMNIST ByClass (Cohen, Afshar, Tapson & van Schaik 2017, derived from NIST
    SD-19; byte-identical IDX mirror `huggingface.co/datasets/Heliosoph/EMNIST`,
    terms not confirmed from that mirror) - train split: digits (labels 0-9) and upper case (10-35).
  * Digits 405,035 glyphs (24 epochs), letters 188,958 (30 epochs),
    alnum 593,993 (24 epochs); EMNIST class frequencies mildly re-balanced
    (sampling weight count^-0.65).
* **Augmentation (freshly rendered every epoch, up to 420k glyphs/epoch):** each
  glyph is drawn into a synthetic printed comb (contiguous or separated boxes,
  black or light/coloured borders 1-3 px, printed dashes, missing borders, faint
  solid or dotted guide lines, neighbouring characters), with character height
  30-120 % of the box (10 % small characters, 12 % overshooting the border),
  stroke-width change (erode / dilate) plus a pen width that does not shrink
  with small characters, ballpoint pressure variation / pen skips along the
  strokes and ink blobs, rotation +-12 deg, slant +-0.28, aspect +-18 %, elastic
  jitter, global rotation +-1.5 deg, blur sigma 0-1.1, noise, uneven light, JPEG
  q30-95 and template-rect misregistration (+-8 % of a box). The **production** segmenter
  (`icr.extract_glyphs`) then cuts and normalises the cells, so the network is
  trained on exactly what it sees at run time (border remnants, clipped strokes).
* **Training terms unresolved:** MNIST was created by **Yann LeCun, Corinna Cortes and
  Christopher J. C. Burges**; [creator page](https://yann.lecun.com/exdb/mnist/) could not be
  reached on 2026-10-09. EMNIST is by **Gregory Cohen, Saeed Afshar, Jonathan Tapson and
  André van Schaik** (2017), derived from NIST SD-19;
  [NIST's creator citation](https://www.nist.gov/itl/products-and-services/emnist-dataset).
  **Their terms for trained models are unconfirmed. A lawyer must review before sale.**
  A mirror's licence label does not establish the creators' terms or a trained-weight exemption.
  Provenance here is from `train_icr.py`, `train_icr_ensemble.py`, `train_icr_styles.py`
  and the existing model documentation; no `Training data/` or student data was opened.

### Accuracy

Held-out = test splits never used for training, each glyph normalised by the
production code (no box). Synthetic boxed = EMNIST **test** glyphs placed in a
printed comb on a template page, mapped to an "original scan" by a random
rotation (+-3 deg) / scale (125-220 %, i.e. ~150-260 dpi) / slight perspective
homography, blurred, noised and JPEG'd, then read end to end with
`BoxedIcr.read_zone` (segmentation + normalisation + CNN). Contiguous and
separated combs, black and light borders, internal blank boxes.

| Model | Held-out test set | Accuracy | Synthetic boxed sheets (chars) | Blank boxes detected |
| --- | --- | ---: | ---: | ---: |
| digits | MNIST test (10,000) | 99.59 % | 99.43 % (14,500) | 100.00 % |
| digits | MNIST test, SD-1 half (5,000; writers disjoint from all training data) | 99.86 % | | |
| digits | EMNIST ByClass test digits (57,918) | 99.65 % | | |
| letters | EMNIST ByClass test upper case (31,346) | 98.29 % | 96.82 % (11,500) | 98.00 % |
| alnum | EMNIST ByClass test digits + upper case (89,264) | 92.34 % | 90.84 % (11,500) | 99.40 % |
| alnum | MNIST test | 96.57 % | | |

Clean benchmark for the recipe: the same network/augmentation trained on
MNIST train only reaches **99.43 %** on the standard MNIST test set.

Caveat on the digit numbers: NIST SD-19 writers overlap across sources - the
first half of MNIST test (SD-3) shares writers with EMNIST train, and EMNIST
test (hsf_4 = SD-1) shares writers with half of MNIST train. The **SD-1 half of
MNIST test** is writer-disjoint from both training sources and is the honest
held-out digit figure.

Low-confidence flag (`p < 0.90` -> review): digits flag 2.90 % of EMNIST test
glyphs and are 99.94 % correct when not flagged; letters flag 13.42 % (99.79 %
correct when not flagged); alnum flag 33.40 % (99.75 %).

Most frequent confusions (EMNIST test): digits 1->7 x21, 4->9 x13, 9->4 x11, 9->7 x9, 5->3 x9, 2->8 x8; letters O->D x81, V->U x57, U->V x28, C->L x19, D->O x19, I->L x16;
alnum O->0 x2794, I->1 x1420, 0->O x435, 5->S x319, 2->Z x210, S->5 x185 (O/0, I/1, S/5, Z/2 are intrinsically ambiguous in a
36-class field - use `digits` or `letters` combs whenever the field allows).

Real sheet (`inputs/Input_1.jpeg`, phone photo, aligned with the built-in
olympiad template): 'Date of examination' 8 boxes read `12072026` (correct)
as one 8-box zone and as DD / MM / YYYY zones; the first "1" is a short,
pen-skipped stroke and gets p = 0.76, so that zone is (rightly) flagged `low`
for review; the other seven digits have p >= 0.93. 'Class' box `1` correct
(p 0.98); `inputs/Input_2.jpeg` (empty boxes) reads blank, not low.

### Speed (i7-14700K, one thread, `cv2.setNumThreads(1)`)

| Stage (10-box zone, ~200 dpi) | ms per character |
| --- | ---: |
| crop from the original (`warp_page_rect`) | 0.016 |
| border location + cell cleaning + 28x28 normalisation | 0.123 |
| `cv2.dnn` forward, one batch per zone | 0.144 |
| **total** (median of per-zone minima / plain mean) | **0.279 / 0.298** |

One thread reads ~3,400 characters/s. Inside one process 8 threads reach only
~4,100 characters/s: the CNN forward releases the GIL and scales (37k chars/s on
8 threads), the Python part of segmentation does not - the runner's process
pool (one GIL per process) is what scales. A sheet with 20 boxed characters
costs ~6 ms of CPU. (The end-to-end synthetic evaluation, which warps zones
out of up-to-2.2x-resolution page images, averages 0.41-0.44 ms/char.)

### Second digits model and the ensemble (`icr_digits_b.onnx`, October 2026)

* **Why:** on real answer sheets the single digits model was right far more
  often than its confidence said (the owner's 1,289-sheet EBSR batch flagged
  70 % of mobile numbers although most were read right). A second model trained
  on different handwriting rarely makes the same mistake, so digits are read by
  both (`icr.DIGIT_ENSEMBLE`): the averaged probabilities give the digit and a
  box the two read differently is unsure.
* **Provenance:** trained for CRATOR by `src/tools/train_icr_ensemble.py digits`
  (same "Slim-PF" architecture and production comb renderer/segmenter as
  `icr_digits.onnx`, label smoothing 0.02, 16 epochs x 420k glyphs). Data: the
  EMNIST/MNIST train splits as above, plus 58 % of each epoch drawn equally from
  (a) digits of 76 handwriting fonts listed in `train_icr_ensemble.py::FONT_FAMILIES` (reported as Google Fonts by the
  script; the exact per-font licence/version manifest and trained-model rights remain unconfirmed; rendered, distorted and re-stroked with a ballpoint pen at train time, never
  shipped) and (b) procedurally drawn stroke digits in the styles the MNIST
  models miss on Indian sheets (open "4", flagged/based "1", barred "7",
  straight-stem "9", flat-topped "3", looped "2"). No real student sheet was
  used for training.
* **Accuracy:** held-out EMNIST+MNIST test 99.55 % (12,000 glyphs, no box).
* **Measured on real sheets** (265 hand-labelled mobile numbers and exam dates
  from the owner's batch; the labels and crops stay outside the repository):

  | Mobile numbers (10 boxes), 126 values | Read exactly | Flagged | Wrong and not flagged |
  | --- | ---: | ---: | ---: |
  | single model, old segmentation, p < 0.90 | 86.5 % | 70.6 % | 1 |
  | single model, new segmentation (faint strokes, ink on borders) | 93.7 % | 54.8 % | 0 |
  | ensemble, new segmentation, Expected value "Every box filled" (0.85, shipped) | 94.4 % | 34.1 % | 0 |
  | ensemble, new segmentation, "Every box filled" at 0.80 / 0.70 (not used) | 94.4 % | 29.4 % / 17.5 % | 0 / 0 |
  | ensemble, new segmentation, no expected value (0.90) | 94.4 % | 46.0 % | 0 |

  On the synthetic benchmark (`tools/bench_icr.py`, 900 mobile numbers) 0.85
  lets through exactly as many wrong values as the old single-model 0.90 rule;
  0.80 and 0.70 let through 1.5-4 times as many, so 0.85 is shipped.

  Exam dates (8 boxes, 139 values): read exactly 74.8 % -> 81.3 %; with the
  date check and "Same on every sheet" 19 % flagged and no wrong date let
  through (without "Same", confidently misread digits remain, about 1.4 % of
  dates, as before).

### Class reader (`icr_class.onnx`, October 2026)

* **Why:** students write their class as 4, 04, 4th, IV, iv, Ⅳ (with bars), 4A or
  4-B; in the owner's batch only 54 % of class boxes held a plain digit (33
  Roman numerals, 20 ordinals, 7 zero-padded, 6 with a section in 144). A
  one-box digit reader can read at most those; the class reader reads the box
  as a whole and returns the class number.
* **Architecture:** 32 x 64 input (`icr.token_image`: the cell's cleaned ink,
  aspect kept) -> conv32 -> pool -> conv48, conv48 -> pool -> conv64 -> pool ->
  conv96 -> pool -> FC 128 -> 12 classes (1..12); 218,636 parameters.
* **Provenance:** `src/tools/train_icr_ensemble.py class` (14 epochs x 160k
  synthetic boxes). Each training box is a token composed from EMNIST
  digits/letters, handwriting-font characters, procedural digits and procedural
  Roman numerals (with or without serif bars), with superscript or inline
  st/nd/rd/th, leading zeros and section letters, drawn in one printed box
  (plain or shaded) with the same pen/scan effects and cut out by the
  production segmenter (`segment_comb` + `cell_ink`). No real sheet was used
  for training.
* **Measured on 140 hand-labelled real class boxes:** 97.1 % read right (all
  76 plain digits, 29/31 Roman numerals, 18/20 ordinals, 7/7 zero-padded, 6/6
  with a section); at the 0.70 threshold 7 % flagged and no wrong class
  accepted; blank boxes read blank. The old one-box digit reading of the same
  boxes: 64 % right, 48 % flagged, 5 wrong values accepted.

## Correction check segmenter (`correction_marks.onnx`, November 2026)

* **What:** for each 4 x 4 pixel cell of a correction window (the printed details of a sheet, one pixel per template
  unit), the chance that it holds handwriting (pen or pencil, any colour) rather than print, paper or scanner noise.
  `src/generic/correction_marks.py` groups the cells into marks; the policy `"corrections"` then asks its second
  stage, boosted trees in the generated module `src/generic/correction_stage2.py` (no model file), whether a mark is
  a correction (ADR-065).
* **Provenance:** trained for CRATOR (SilverZone) on 22-23 November 2026 by `tools/correction_model/train.py`
  (README there: inputs, steps, seed 20261122, versions; round 2, v6: from v4 with scans changed at the window's
  edges, saved again and resampled; round 3, v7: black print shifted against the labels, a fresh set's clean sheets;
  v9, shipped: v7 retrained to look at the window at half its resolution); the second stage by
  `tools/correction_model/pooled_cross_validate.py` and `pooled_final_stage.py`. Weights are original to this project. **Training data: the owner's own scanned sheets** (clean windows
  of his batches with synthetic pen and pencil marks drawn on them, handwriting cut from other sheets of his, and
  for the second stage 3,826 of his sheets of eleven batches labelled by eye, mark by mark where they hold a mark),
  which stay on his PC; none of it is in the repository.
  Fonts used to draw marks are Windows' own. No third-party dataset is used.
* **Architecture:** input `1 x H x W x 4` uint8 at half the window's resolution (the crop's ink per channel against
  its paper, B, G, R, and the template picture's fixed print); 2 x 2 stride-2 conv (24) -> depthwise 3 x 3 + 1 x 1 (24) -> 2 x 2 stride-2 conv
  (32) -> six depthwise-separable residual blocks (32, dilations 1, 2, 4, 8, 1, 2) -> 1 x 1 conv -> one logit per
  cell. 12,697 weights; exported with `torch.onnx.export(opset_version=13, dynamo=False)`.
* **Accuracy and speed:** ADR-065 (hold-out sets by kind, field and ink; the owner's 7,117 sheets against WP-L's
  blind labels; with the cut, about 10 ms a sheet on a P-core with one thread).

## Free-text recogniser (`ppocr/PP-OCRv6_small_rec.*`)

* **Model:** PaddlePaddle **PP-OCRv6_small_rec** (5.2 M params, LCNetV4 backbone,
  EncoderWithLightSVTR neck, CTC head; 50 languages incl. English handwriting).
* **Source:** official PaddlePaddle ONNX export,
  `https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx` (revision
  `b8f84f0b80c529de40b4fbb3544b84fa7233a513`, file `inference.onnx`, renamed).
  The dictionary `PP-OCRv6_small_rec.dict.txt` is the `PostProcess.character_dict`
  list of that repository's `inference.yml` (18,708 entries, one per line;
  CTC blank = index 0 and space = last index are added by the loader).
* **Licence and modifications:** Apache-2.0; the exact upstream text and official model card
  are in `legal/third_party/pp-ocrv6-small-rec-onnx-b8f84f0b80c529de40b4fbb3544b84fa7233a513/`.
  The pinned publisher repository lists no upstream NOTICE file (API inventory read 2026-10-09).
  CRATOR did **not** convert this model to ONNX: the official file was already `inference.onnx`.
  The local ONNX SHA-256 matches the pinned official LFS SHA-256:
  `5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634`.
  [Publisher blob metadata](https://huggingface.co/api/models/PaddlePaddle/PP-OCRv6_small_rec_onnx/revision/b8f84f0b80c529de40b4fbb3544b84fa7233a513?blobs=true).
  CRATOR renamed it to `PP-OCRv6_small_rec.onnx`, extracted the dictionary from `inference.yml`
  as described above, and encrypts the file at build time; the weights are unchanged.
  [Pinned publisher file inventory](https://huggingface.co/api/models/PaddlePaddle/PP-OCRv6_small_rec_onnx/revision/b8f84f0b80c529de40b4fbb3544b84fa7233a513)
  / [model card](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/raw/b8f84f0b80c529de40b4fbb3544b84fa7233a513/README.md).
* **Training data:** PaddlePaddle's (see the PP-OCRv6 technical report,
  arXiv:2606.13108). Their benchmark: handwritten English 61.1 % line accuracy vs
  50.9 % for PP-OCRv5_mobile.
* **Why this model:** compared on the 8 real handwritten contact fields of
  Input_1/Input_2 and on 300 synthetic handwriting-font form fields:

  | Candidate (official PaddlePaddle ONNX) | Size | CER, 8 real fields (99 chars) | CER, 300 synthetic fields | ms / line, 1 thread |
  | --- | ---: | ---: | ---: | ---: |
  | **PP-OCRv6_small_rec** (chosen) | 21.2 MB | 5.1 % | **0.44 %** | ~18 |
  | en_PP-OCRv5_mobile_rec | 7.8 MB | 4.0 % | 0.93 % | ~17 |
  | PP-OCRv6_tiny_rec | 4.5 MB | 10.1 % | 2.61 % | ~5 |

  CER = character error rate, case-insensitive, spaces ignored, after the
  charset restriction and post-fixes. Real fields: Input_1 name/mobile/e-mail/
  WhatsApp ("Kriti Singh", "794812432", "kritisingh98@gmail.com", "kriti98") and
  Input_2 ("ASHOK ATRI", "3333333333", "AshokAtri@gmail.com", "mynameisashok").
  PP-OCRv6_small reads `Koiti Singh`, `794812432`, `keitisingh98@gmail.com`,
  `koiti98`, `ASHOK ATRI`, `3333333333`, `ashokatei@gmail.com`, `mynameisashoe`;
  every wrong field is flagged `low` (conf 0.48-0.78) and none of the exact
  ones is (`ASHOK ATRI` 0.96, the phone numbers 0.99-1.00).

  PP-OCRv6_small has the lowest error on the larger synthetic set and the
  official handwriting benchmark at the same speed as en_PP-OCRv5_mobile (the
  two are within one character on the 8 real fields). PP-OCRv6_tiny is 4x faster
  but 2-4x less accurate. `cv2.dnn` cannot load these SVTR graphs, hence
  onnxruntime in a separate process.
* **Decoding:** greedy CTC restricted per field (`digits` and `mobile` = 0-9 and +, with
  O/o/D/Q->0, I/l/|->1, Z->2, S->5, b/G->6, T->7, B->8, g/q->9 folded in;
  `email` = a-z 0-9 @ . _ - + with upper case folded to lower case; `name` =
  letters, space, `. ' -`; `alnum` = letters + digits; `text` = printable ASCII).
  `conf` = minimum per-character probability; `low` when `conf < 0.90` or the
  crop has ink but no text.

* **On the graphics card (ADR-059):** the card process (`src/generic/hw_card.py`) reads this same model with two
  nodes added **in memory** (`src/generic/hw_columns.py`): a `Gather` of the 96 classes any field's charset uses,
  after the final softmax, as a **second** output, and a `ReduceSum` of the softmax over all classes (each frame's
  total, which must be 1: every answer of the card is checked with it) as a **third**. Nothing before them changes and
  the first output stays, so the model computes what it computed; only the 96 columns and the totals come back from
  the card instead of all 18,710 (48-383 MB a batch, which took about as long as the model: 63.9 s -> 40.5 s of card
  time on 1,986 sheets). No second file is
  shipped or kept in step: the node is appended to the decrypted bytes at start-up (protobuf fields, no `onnx`
  package). The processor (the reader processes, the audits, the guard's re-reads) reads the file as shipped. The
  first 8 batches of every reading are also read for the full output on the card, and the columns must be bit for
  bit its columns; otherwise, or when the card does not take the added node, the card reads the full output, and
  when it cannot read at all the processor reads. The SHA-256 above is of the shipped file, which is unchanged.

### Speed (separate process, onnxruntime 1.23.2, `intra_op_num_threads=1`)

* one text line: ~17-23 ms on one core (lines are batched by width);
* The olympiad contact band (4 fields per sheet): 86 ms CPU per sheet ->
  11.6 sheets/s for one process; 4 processes 43 sheets/s, 8 processes 70
  sheets/s, 12 processes 80 sheets/s (~4,800 sheets/min, 321 lines/s) on the
  i7-14700K (8 P + 12 E cores).
