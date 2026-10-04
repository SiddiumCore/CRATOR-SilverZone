---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, decision/adr, accuracy, performance]
---

# ADR-013 — Zone codes, boxed ICR and offline handwriting

- Status: accepted
- Date: 2026-10-03
- Platforms: shared

## Context

The generic platform reads more than bubbles: barcodes and QR codes, one
character per printed box (roll numbers, dates), and free handwriting (names,
phone numbers, e-mails). The owner asked for page-wide barcode reading to be
replaced by drawn zones (barcode_1, barcode_2 … by position), for QR support,
and for the fastest, most accurate open-source ICR that keeps up with OMR speed
(1,800+ sheets/min on the Mac reference; on the i7-14700K the round-3 run
measured 3,740 sheets/min with 8 workers and 4,753 with 20). Gemini
handwriting stays available (owner decision: keep both).

## Decision

**Codes (`kind: barcode | qr`).** Read only inside their zone, from the original
scan (`geometry.warp_page_rect`), with zxing-cpp and an explicit format tuple
per zone (`zones._formats_for`, cached) so unrelated symbologies are never
tried. A code zone is `required` by default: an unreadable code flags the sheet
for review unless the author unticks it. New zones are named by screen position
(left to right, top to bottom) until the author renames them.

**Boxed ICR (`kind: icr`).** `src/generic/icr.py` (`BoxedIcr`) runs inside the
sheet worker threads: locate the printed comb, clean each cell, MNIST-style
28×28 glyph, one batched `cv2.dnn` forward per zone. Three tiny CNNs trained for
CRATOR (`src/tools/train_icr.py`, MNIST + EMNIST, original weights): digits,
capital letters, letters+digits. ~0.3 ms per character, so a sheet with 20
boxes costs ~6 ms of CPU and never slows the run. One reader per thread (nets
are not thread-safe); no locks on the hot path.

**Offline handwriting (`kind: handwriting`, `engine: "local"`).**
`src/generic/handwriting_local.py` (`LocalTextReader`): PaddlePaddle's official
ONNX export of **PP-OCRv6_small_rec** (Apache-2.0) on onnxruntime, one session
with one thread per process, CTC decoding restricted to the zone's text kind
(`name`, `digits`, `email`, `alnum`, `text`; look-alikes folded, e.g. O→0 in a
phone number) plus e-mail/digit post-fixes. Minimum probability over the
letters and digits < 0.90 → the value is flagged "Handwriting unclear" for
review. Word gaps never count, and in `name`/`text` fields neither do `.`, `'`,
`-` and `,` (`handwriting_local.SEPARATORS`): on the owner's 1,289-sheet EBSR
batch 59 of 88 flags came from such a character alone while every letter scored
0.94 or more; with the rule 29 remain (misreads, shifted or crossed-out names),
no sheet newly flagged and no value changed.

- A text line costs ~20 ms, far more than a whole OMR sheet, so offline zones
  are read in the **handwriting process** (`main.py --handwritingOnly`), never in
  the bubble workers. Each sheet is aligned once; Gemini crops go to the API,
  offline crops to a spawned pool of reader processes
  (`handwriting.LocalZoneReader`). Rows land in the same checkpointed
  `handwriting.jsonl` (`values`, `uncertain`, `error`) the review and exports
  already merge.
- The CPU budget reserves a quarter of the machine (2–8 processes) for the
  readers when a run reads offline zones (`cpu_budget.offline_handwriting_reserve`,
  passed as `--hwProcesses`); the OMR worker recommendation shrinks
  accordingly. Re-reading from Results uses CPU count − 2 (max 12).
- One value per zone (or a `rect` per output in JSON): the offline reader cannot
  split one box into several values the way Gemini does. A Gemini key is only
  required when the template has Gemini zones.
- Template tests (`/api/templates/test`) read offline zones in-process so authors
  see the values before a run.
- A reading stopped part-way (Stop handwriting only, a crash) keeps what it read:
  `handwriting.keep_partial_results` writes the checkpoint's rows into the run
  record and copies the checkpoint beside them, so Results can continue without
  reading, or paying Gemini for, those sheets again.

**Not flagging unclear text (round 2).** An `icr` or `handwriting` zone may set
`flagUnclear: false`: it is still read, but a low-confidence value does not put
the sheet in review. `fields.normalize_zone` stores the key only when it is
`false` (and never on code zones, which keep `required`); `assemble` flags a low
ICR read only when `zone.get("flagUnclear", True)`, and `fields.quiet_columns`
tells `runstore` and the template test which handwriting columns stay quiet.

**Zones outside the marker frame.** Zones are cut from the original scan, so
they may extend beyond the frame by up to `fields.ZONE_MARGIN` = 0.5 of the page
width/height on each side (round 2; it was 25% before): Silverzone prints its
date and class boxes below the bottom markers, and EBSR sheets print contact
boxes outside the frame. The drawer shows that area from `reference_full.jpg`
([[ADR-015 - Template Drawer Vision]]).

## Alternatives considered

- Running offline handwriting in the sheet workers: one 4-field contact band
  (~86 ms) costs more than the whole OMR sheet; it would cut OMR speed several
  times over.
- en_PP-OCRv5_mobile_rec (7.8 MB, CER 4.0% real / 0.93% synthetic) and
  PP-OCRv6_tiny_rec (4.5 MB, 4× faster, CER 10.1% / 2.6%): v6_small had the
  lowest error on 300 synthetic fields and PaddlePaddle's handwriting benchmark
  at the same speed as v5_mobile.
- `cv2.dnn` for the text recogniser: it cannot load the SVTR graph, hence
  onnxruntime.
- TrOCR / large VLMs offline: far too slow on CPU for thousands of sheets.

## Validation

- Boxed ICR: MNIST test 99.59% (writer-disjoint SD-1 half 99.86%), EMNIST
  letters 98.29%; end-to-end synthetic boxed sheets 99.43% (digits); real
  Silverzone date `12072026` and class box read correctly; empty boxes read
  blank (`tests/test_icr_boxed.py`, `tests/test_icr_real_sheet.py`).
- Offline handwriting on the 8 real contact fields of Input_1/Input_2: CER 5.1%;
  both phone numbers exact; every wrong field flagged for review, no correct one
  flagged. Throughput: one process ~11.6 contact bands/s; 8 processes ~70/s
  (`tests/test_icr_handwriting_local.py`, `tests/test_handwriting_offline.py`,
  including a full agent run with offline zones and no Gemini key). Separator
  rule: `test_word_gaps_and_initial_dots_do_not_flag_a_name` and
  `test_unsure_letter_still_flags` in `tests/test_icr_handwriting_local.py`.
- Partial results: `tests/test_handwriting_partial.py` (rows read before a stop
  are kept with their checkpoint; nothing read keeps nothing); post-run Stop
  reading, `again` and kept values: `tests/test_followups_round3.py`,
  `tests/test_results_round3.py`.
- `flagUnclear` normalisation: `tests/test_review_extent.py`.
- Model files are pinned by SHA-256 in `src/generic/models/MODELS.md` and
  checked by `tests/test_icr_boxed.py::test_model_files_match_models_md`.

## Related code and notes

`src/generic/zones.py`, `src/generic/icr.py`, `src/generic/handwriting_local.py`,
`src/generic/handwriting.py`, `src/generic/fields.py` (`LOCAL_TEXT_CHARSETS`,
`local_text_targets`, `ZONE_MARGIN`), `agent/cpu_budget.py`, `agent/app.py`
(`start_run`), `agent/api.py` (`/api/runs/handwriting`), `src/generic/models/MODELS.md`,
[[ADR-011 - Generic Template Model and Library]], [[ADR-012 - Hybrid Process and Thread Runner]],
[[ADR-014 - Run Record and Output Contract]].
