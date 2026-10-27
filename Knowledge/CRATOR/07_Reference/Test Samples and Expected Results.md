---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-07
tags: [crator, reference/tests]
---

# Test samples and expected results

In-house edition, Second mark **Decide** ([[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]], `tests/test_decide_policy.py`): `Input_2.jpeg` reads
`DDCCBBAADD`, questions 11-19 blank (crosses over empty bubbles cancel), 20 `A` (a small x inside the bubble),
`ABCDABCDAB` (scribbles), `BBBBBCCCCC` (hashes), `C` x10 (loops); `Input_1.jpeg` reads exactly as the ordinary reader.
`tests/test_current_omr_samples.py` reads the legacy `templates/main` without Decide and keeps the values below.

Baseline inputs are `inputs/Input_1.jpeg` (flat scan) and `inputs/Input_2.jpeg`
(phone photo, outlined pen marks). Sheets with student details are personal
data: blur school and student details in anything shared (owner decision).

## Generic runs (built-in `olympiad-50`)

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

## Command line without a template (`main.py -i inputs`)

- Reads with the built-in Olympiad template (the app's default; the legacy
  `templates/main` runner was removed with the old engine, ADR-024): 67 columns
  (`File`, 62 template columns, `Status`, `Review Notes`, `Folder`,
  `File Path`), both sheets `OK`, all `F001`–`F050` populated, Input_1 codes
  `S93400` / `00AA` / `001F04`, four blank contact fields when handwriting is
  not read. These are the values the legacy runner wrote (63 shared columns,
  0 differences; it named the file column `FILENM` and added
  `Template Used=Main`).

## Suites

- `python -m pytest -q tests` — generic platform gate: real-subprocess runs,
  run record and review, drawer/designer/print/evaluation APIs, calibration,
  ICR (model SHA-256s, MNIST/EMNIST accuracy, real sheet), offline handwriting,
  unicode paths, re-run safety, PDFium concurrency, CPU budget.
- `tests/test_sheet_engine.py` — CRATOR's own engine (ADR-024): template and
  settings messages, bubble layout, reading, integral averages equal to
  `cv2.mean`, one template shared by threads, corner-only marker search. The
  upstream OMRChecker suite `src/tests` was removed on 7 October 2026.
- Release tests also cover marker alignment, bounded light marks, lazy
  Matplotlib, Finder metadata, checkpoint resume,
  symlink/Unicode path matching, atomic JPG/Access output, duplicate-start
  rejection, finalizer cancellation, updater behavior, UI/assets, shutdown, and
  released port.

Do not make paid Gemini calls unless the requested validation requires them. When used, never record the key or private prompt payload in this vault.
