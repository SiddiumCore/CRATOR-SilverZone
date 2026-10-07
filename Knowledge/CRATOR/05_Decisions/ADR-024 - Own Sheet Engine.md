---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-07
tags: [crator, decision/adr, omr, licence, performance]
---

# ADR-024 — CRATOR's own sheet engine

- Status: accepted
- Date: 2026-10-07
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261007-04)

## Context

CRATOR started as a fork of OMRChecker (MIT). The fork's engine (template
loading, marker straightening, bubble reading, settings, about 5,000 lines in
`src/core.py`, `src/template.py`, `src/processors/`, `src/schemas/`,
`src/defaults/`, `src/entry.py` and helpers) shipped inside the app, so the MIT
licence text had to ship with it, and that text tells every recipient they may
"use, copy, modify, merge, publish, distribute, sublicense, and/or sell" the
software. The owner did not want that sentence in the product. The notice can only be
dropped by removing the MIT-licensed code. The owner asked: "try your code
maybe you can even improve it… If we achieve better results… try it, if not
revert… no problem in keeping the license."

## Decision

- **CRATOR's own engine in `src/engine/`** (about 1,250 lines), written fresh
  with its own structure and names:
  - `settings.py`: `Settings`, `DEFAULTS` (only what is used), `LIMITS` (range
    checks with readable messages), `LIGHT_MARK_LEVELS`;
  - `labels.py`: field types, label ranges (`q1..20`), column order;
  - `sheet.py`: `SheetTemplate`, with checks that name each problem, bubble
    layout, `straighten`, `read`, `draw_layout`, `joined_answers`;
  - `steps.py`: the straightening steps by their template names
    (`CropOnMarkers`, `CropPage`, `FeatureBasedAlignment`, `GaussianBlur`,
    `MedianBlur`, `Levels`);
  - `marks.py`: bubble measurement and the thresholds;
  - `imaging.py`: resize, contrast and quad warp helpers.

  `src/log.py` (console log), `src/events.py` (progress events) and
  `src/generic/crop_check.py` (CRATOR's own crop acceptance, moved unchanged
  from `src/entry.py`) replace the remaining helpers.
- **Same results, by design.** Same `template.json` and `config.json` format,
  same parameter values, same order of arithmetic. Every detail that changes a
  pixel or a threshold was matched:
  - averages are `cv2.mean`'s sum × (1/n), not sum/n (they differ on 26% of
    random boxes);
  - bubble positions add the gaps one step at a time in floating point and
    round at the end;
  - marker outlines are drawn on the working page before the warp;
  - corner arithmetic is float32.
- **Faster:**
  - the marker size is searched only in the four corner regions, and those
    per-corner matches are reused;
  - bubbles are measured with integral images, a whole block at once;
  - one `SheetTemplate` is shared by all threads of a process (steps keep no
    state; `FeatureAlign` keeps an ORB detector per thread).
- **Every run uses the generic runner.** `main.py` sends every template
  through `run_generic`. The agent always did (`--generic`); only command-line
  calls with an old template took the legacy entry pipeline. Without
  `--template` the command now reads with the app's default, the built-in
  Silverzone template. On the two sample sheets it writes every value the
  legacy command wrote (63 shared columns, 0 differences, barcode codes
  included). `templates/main` read through the generic runner gives the same
  answers but has no barcode zones, and the legacy pipeline used to add those
  codes itself. It stays the template of the contact path
  (`--contactInfoOnly`).
- **Removed:**
  - the legacy entry pipeline (`src/entry.py`) and the in-process legacy
    contact extraction;
  - `--setLayout`: the command explains and exits 2; the agent already
    refused it, and layout checks are Templates → Test on sample sheets;
  - `auto_align`: no template or config enabled it; the key is accepted and
    ignored;
  - debug image windows and stacks: `outputs.*` keys are accepted and
    ignored;
  - the upstream test suite `src/tests`: the current-product tests moved to
    `tests/`, and the engine contracts are in `tests/test_sheet_engine.py`;
  - the libraries only the old engine used: deepmerge, dotmap, jsonschema,
    screeninfo (and the test-only freezegun, pytest-mock, syrupy);
  - `csv_merge_auto.py` and `Delete_all_the_rest_except_result.py`: helpers of
    the legacy pipeline (merging per-folder CSVs, deleting its output folders).
- **Assets and notices:**
  - the marker images were byte-identical to an OMRChecker sample, so they were
    replaced with CRATOR's drawn marker (`src/design/compile.write_marker`).
    This covers `templates/omr_marker.jpg`, `templates/main/`,
    `templates/library/silverzone-olympiad/` and `inputs/`;
  - `THIRD_PARTY_NOTICES.md` no longer carries the OMRChecker licence;
  - OMRChecker's sample scans stay in `samples/` as repository-only test data
    with their licence in `samples/NOTICE.md`; they are never bundled.

## Alternatives considered

- **Keep the fork with the MIT notice.** Lawful and the owner accepted it as
  the fallback, but the notice stays in every copy.
- **New algorithms (for example a different threshold or marker detector).**
  Rejected for this change: the existing reading is calibrated and proven on
  thousands of real sheets. Any algorithm change needs its own measured
  decision; this one had to give identical answers.
- **Keep the legacy CLI pipeline on the new engine.** It was unused by the app
  and doubled the surface to test.

## Consequences and risks

- The template file keeps OMRChecker's key names (`fieldBlocks`,
  `preProcessors`, `CropOnMarkers`, `QTYPE_MCQ4`, …) so existing templates keep
  working; these are names in a file format, not program code. The copied-code
  check finds only two 3-line template JSON examples that list those names.
- `--setLayout` and the debug windows are gone for command-line users;
  `show_image_level` and similar keys no longer do anything.
- The designer still warns about non-Latin characters in templates (written
  when the old loader used the platform encoding; the engine reads UTF-8). The
  warning stays until such labels are checked end to end.
- A template that starts with a byte-order mark loads, as before. Whole numbers
  may be written `666.0`, as the old schema allowed; they are stored as integers.
- The contact region (`infoExtraction.region`) keeps the old limits: x and y
  0 or more, width and height 1 or more.
- Better than before: a wrong step option value (`marker_rescale_steps: "x"`,
  `sheetToMarkerWidthRatio: 0`) is a template problem with a message, not a
  crash. A marker larger than every corner region is reported as not found,
  not a crash (the old whole-page search could pick a size too large for the
  corners and then fail).
- The packaged self-test of both executables straightens and reads a drawn
  sheet (`check_processors`), so a frozen build without templates still runs
  the engine once.

## Invariants

- The engine gives the same pages, matrices, marker centres, answers and
  per-field statistics as before; any change to reading is its own decision.
- No OMRChecker code, image or text is part of the application. `samples/` is
  never bundled.
- One template instance per process is safe to share between threads.

## Validation

- **Same results.** Side by side, old against new, 6,886 sheets: every
  OMRChecker sample, the mobile tests, `inputs/` with three templates, 400
  Silverzone sheets, and the owner's 1,289 scans with three templates and both
  Light marks levels. Zero differences: pixel-identical pages, identical
  matrices, marker centres, answers and statistics. The full runner comparison
  (status, issues, values, raw marks, stats, zones, light flags, `M`, size)
  also found 0 differing sheets.
- **New markers.** The old marker image was 160×159 and scaled to 37×36; the
  new one is 160×160 and scales to 37×37. At the size the search picks, both
  scale to the same pixels. The 404 sheets read with them have exactly the same
  matrices and statistics as before.
- **Speed**, measured with `tools/bench_speed.py` through the real command
  (i7-14700K, 2 alternating rounds, reading rate in sheets a minute):

| Batch | Workers | Before | After | Gain |
|---|---|---|---|---|
| 400 Silverzone | 8 | 3,831 | 6,342 | 1.66× |
| 400 Silverzone | 24 | 4,701 | 8,848 | 1.88× |
| 1,289 EBSR | 8 | 4,001 | 6,942 | 1.74× |
| 1,289 EBSR | 24 | 5,106 | 11,546 | 2.26× |

  On one thread, straightening plus reading went from 75.4 to 36.9 ms a sheet.
- **Tests.** `tests/test_sheet_engine.py` covers:
  - template and settings messages (whole numbers written `666.0`, wrong
    step option values, contact region limits);
  - bubble layout rounding;
  - reading filled, blank, double and thin marks;
  - integral averages equal to `cv2.mean` bit for bit;
  - one template shared by 8 threads;
  - a marker too large for every corner, found as missing without a crash;
  - the corner-only search choosing the whole-page search's size and
    positions on all 7 bundled marker sheets.

  Full suite: see [[Current_Progress]].

## Related code and notes

`src/engine/`, `src/log.py`, `src/events.py`, `src/generic/crop_check.py`,
`src/generic/runner.py`, `main.py`, `agent/app.py` (layout preview),
`THIRD_PARTY_NOTICES.md`, `samples/NOTICE.md`, `tests/test_sheet_engine.py`.
Supersedes the engine parts of
[[Knowledge/CRATOR/05_Decisions/ADR-008 - Lazy Matplotlib Loading|ADR-008]] and
[[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019]]: the
behaviour is the same, the code is new.
