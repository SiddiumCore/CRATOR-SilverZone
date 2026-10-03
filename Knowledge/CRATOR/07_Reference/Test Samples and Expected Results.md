---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-03
tags: [crator, reference/tests]
---

# Test samples and expected results

Baseline inputs are `inputs/Input_1.jpeg` (flat scan) and `inputs/Input_2.jpeg`
(phone photo, outlined pen marks). Sheets with student details are personal
data: blur school and student details in anything shared (owner decision).

## Generic runs (built-in `silverzone-olympiad`)

- two rows in deterministic input order; columns per the
  [[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]];
- all `F001`–`F050` populated on both sheets (Input_1 `F001 = C`), `Subject S
  Code = S93400` and `Paper Type = 00AA` on Input_1; both sheets `ok`;
- identical values at one and many workers (A/B over 24,800 cells: 0
  mismatches) and after calibration;
- handwriting columns blank with handwriting off. Offline reader on the four
  contact boxes: `Mobile_No` exact on both sheets (`794812432`, `3333333333`),
  CER ≈ 5% overall, every misread flagged for review.
- A template drawn on Input_1 reads both sheets with the same answers as the
  built-in, and reads Input_1 skewed by up to ±5° (rotated on a larger canvas).
  Input_2's barcodes are not decodable in the photo (the built-in reads them
  blank too); a drawn template flags them for review because drawn code zones
  are required by default. Input_2 Q46 is a faint outline and may be flagged
  "unclear" by a drawn template (correct behaviour).

## Legacy runner (`templates/main`)

- 65 ordered columns; `Template Used=Main` for both; all `F001`–`F050`
  populated; four blank contact fields when Gemini is off; non-empty Access file
  matching CSV fields/values.

## Suites

- `python -m pytest -q tests` — generic platform gate: real-subprocess runs,
  run record and review, drawer/designer/print/evaluation APIs, calibration,
  ICR (model SHA-256s, MNIST/EMNIST accuracy, real sheet), offline handwriting,
  unicode paths, re-run safety, PDFium concurrency, CPU budget.
- `src/tests` — upstream OMRChecker suite; its known legacy failures (obsolete
  sample snapshots) are unchanged by the generic work.
- Release tests also cover marker alignment, bounded light marks, lazy
  Matplotlib and level-6 plot size, Finder metadata, checkpoint resume,
  symlink/Unicode path matching, atomic JPG/Access output, duplicate-start
  rejection, finalizer cancellation, updater behavior, UI/assets, shutdown, and
  released port.

Do not make paid Gemini calls unless the requested validation requires them. When used, never record the key or private prompt payload in this vault.
