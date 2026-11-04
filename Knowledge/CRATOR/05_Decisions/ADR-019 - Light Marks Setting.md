---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-12
tags: [crator, decision/adr, accuracy, omr]
---

# ADR-019 — Light marks setting

- Status: accepted
- Date: 2026-10-04
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261004-03)

## Context

The owner asked how to set the detection threshold: in a roll-number grid one
bubble had only a thin, light pen circle drawn inside it, and it was read as
blank. He asked for a setting with example images showing up to which marks
each level reads, and what "Unclear-mark sensitivity" does if not that.

How bubbles are read (`src/core.py`, unchanged at Standard): each bubble's value
is the mean grey of its box; per question the largest jump between sorted
neighbours sets the threshold when it is at least `MIN_JUMP + CONFIDENT_SURPLUS`
(15 + 3), otherwise the page-wide threshold is used. If no bubble passes, a
centre-ink fallback counts pixels darker than 180 inside the box minus 22% on
each side. A thin light circle barely moves the mean and lies mostly in that
trimmed border, so both miss it. "Unclear-mark sensitivity"
(`review.lowConfidenceMargin`) only decides which marks that are read are
flagged because they are close to the threshold; it never changes what is read.

## Decision

- **Template setting** `crator.review.lightMarks`: `"sensitive"` or
  `"very-sensitive"`; absent means Standard (`fields.light_marks_level`;
  unknown values normalise to Standard and are not stored, so old templates and
  run snapshots compile byte for byte as before). UI label **Light marks**:
  "What counts as a mark: how faint a mark may be and still be read."
- **Standard is the engine as it was.** The centre-ink fallback's constants are
  now tuning-config values (`stroke_params`, defaults equal to the old
  constants), and the tuning config has a `light_marks` section that
  `runner.build_tuning_config` fills from the template's level
  (`defaults.LIGHT_MARK_LEVEL_PARAMS`; off for Standard).
- **A higher level is a second look, only at questions the Standard reading
  leaves blank** (`ImageInstanceOps.get_light_mark_flags`): it can fill a blank
  answer but never change one. Ink is measured against the question's own paper
  (the 90th percentile of the pixels inside its bubbles): a pixel counts when it
  is at least `INK_DROP` darker. A bubble is marked when at least 3% of its
  inner region (box minus 20% per side, so circles drawn inside a ring count) is
  ink and 3 percentage points more than the cleanest option of the question, so
  printed rings and letters that every option has never count; and never more
  than half of the options (a darker half is shading or print). Levels:
  Sensitive `INK_DROP` 45, Very sensitive 35. Single-bubble questions are left
  to Standard.
- **Nothing changes silently.** `field_stats` gains a fourth value
  (`light_mark_used`); `assemble._stat` still accepts 3-value stats. Every
  answer read only by the second look gets the issue `light_mark`, "Light mark:
  read because Light marks is set to Sensitive" (joined grids name the
  position), instead of `low_conf` for that answer. Results has a **Light marks**
  filter; the reason reads "Light mark, read because Light marks is set to
  Sensitive". The run record's `stats` keep their 3-value format.
- **Where it is set:** the drawer's Template settings → Reading (above
  Unclear-mark sensitivity, each with its one-line meaning), and the test
  window's Calibrate bar so the same sample sheets are re-read live
  (`calibrate.apply_calibration` and `POST /api/templates/{id}/calibrate`
  accept `lightMarks`; a bad value is rejected before a built-in is copied).
  `POST /api/templates/test` now reports the template's saved
  `lowConfidenceMargin` and `lightMarks`, not the calibrated ones it read with
  (the window compares with the saved values). Saving a design again keeps the
  template's reading settings (`agent/api_design.py`).
- **Truthful examples:** `src/tools/make_light_mark_examples.py` renders the
  built-in Quick test sheet with the designer, draws 13 marks from pen fill to
  an empty bubble (graphite grain, ballpoint ink, light strokes, a smudge, an
  erased mark), "scans" it (rotation, blur, noise, JPEG), reads it with
  `SheetProcessor` at each level and writes the bubbles it read
  (`web/src/components/light-marks/*.webp`, cut from that scan) and
  `examples.json`. It refuses to write unless the table holds under 12 small
  changes to the scan and each level reads a run from the strongest example.
  `tests/test_light_marks.py` rebuilds the table and compares it with the file.

## Alternatives considered

- **Lower `MIN_JUMP` / `CONFIDENT_SURPLUS`** (the darkness jump) for the higher
  levels: measured, a jump of 12–16 added smudge and erased-mark reads
  (+1 to +10 points) and no wanted mark the centre-ink look did not already read.
  Lowering `MIN_JUMP` for the whole page would also change the page-wide
  thresholds (`get_global_threshold` uses it for the outlier test) and so
  answers Standard reads.
- **Absolute dark-pixel threshold 200–210 with a smaller margin**: read 50–94%
  of the synthetic light smudges, because on grey or tinted paper the paper
  itself is near that value. The relative measure fixed it.
- **Black-hat (thin dark line) filter**: rejected smudges well but lost most
  faint scribbles and light pencil fills.
- **A single looser pass instead of a second look**: could change answers that
  Standard reads and makes "read only because of the setting" undefined.

## Validation

Synthetic marks (real engine, strength 0.8–1.1 = a typical mark; designer Quick
test and Standard exam sheets, clean and harsh scans; EBSR pink-ring sheet with
synthetic marks; read / total):

| Mark | Standard | Sensitive | Very sensitive |
|---|---|---|---|
| Pen, pencil, half fill, tick, cross, small dot | all | all | all |
| Thin pen circle (Quick test clean / harsh / EBSR) | 0/30, 0/22, 8/25 | 29/30, 18/22, 25/25 | 30/30, 22/22, 25/25 |
| Faint scribble (Quick test clean / Standard exam clean / EBSR) | 0/24, 0/53, 0/24 | 24/24, 53/53, 18/24 | all |
| Light smudge (Quick test clean / EBSR) | 12/14, 0/20 | 12/14, 18/20 | 14/14, 20/20 |
| Erased mark (Quick test clean / Standard exam clean / EBSR) | 0 | 0/17, 1/54, 4/32 | 10/17, 19/54, 18/32 |
| Empty bubble, printed letter only (all five sets) | 0 | 0 | 0 |

Wrong option read: 0 in every set and level. On the committed example sheet the
levels read 7, 9 and 11 of the 13 examples; on 100 other scans each example
agrees at least 98 times (thin pen circle 99, very faint scribble 98).

Real and fixture sheets, added answers (Standard → level; existing answers
changed: 0 everywhere; every added answer flagged):

| Corpus | Sensitive | Very sensitive |
|---|---|---|
| Owner's EBSR batch, 1,289 real sheets (local only, counts only) | 44 on 32 sheets: 14 in Q1–30, 29 in Q31–50 (not on the paper, so stray strokes; the added marks are 26–71 grey levels below the paper, real ink), 1 choice | 117 on 71 sheets |
| `tests/fixtures/ebsr` (3), Olympiad `bench_in` (400), demo Class Test (40), designer references (4) | 0 | 0 |
| Demo Final Exam (64) | 1: the deliberately half-hearted mark of EXAM_019 | 2 (also EXAM_045) |

- Standard unchanged: 1,964 of 1,964 sheets/files identical before and after
  (generic runner over the fixtures, bench, stress, demo and reference sets and
  the 1,289 real sheets as hashes, plus 19 legacy entry-point CSV outputs).
- Speed, one thread, CPU per sheet (3 interleaved rounds): Standard 92.8 ms vs
  93.3 ms before (Olympiad), 136.4 vs 137.9 (designer exam); Sensitive and
  Very sensitive +1–5% (blank questions get the second look).
- `tests/test_light_marks.py`, `tests/test_calibration.py`.
- Follow-ups after an independent review (no defects found): choosing the active
  level, or a stepper at its limit, adds no undo step and runs no re-test; the
  test endpoint falls back to the defaults for a malformed saved
  `lowConfidenceMargin` / `lightMarks` (was a 500); the UI and guide call the
  margin "Unclear-mark sensitivity" everywhere (was "Flag sensitivity" in the
  test window; guide ids unchanged). A question with a single bubble never gets
  the light look (it needs a cleanest option to compare with). A double light
  mark on a single-answer question reports both `multi` and `light_mark`
  (intended: it says why the marks were read at all).
- The example table is pinned exactly on the build machine; pdfium, reportlab,
  OpenCV's JPEG encoder or numpy's random streams could flip a borderline
  example on another platform or version (agreement on other scans is 98–99 of
  100 for the faint ones). Report such a difference; do not regenerate the
  table without a fresh measurement.

## Invariants

- Standard reads exactly as before; a higher level only fills blanks and flags
  each one; an empty printed bubble is never read.
- The example table on screen equals what the engine reads (pytest).

## Related code and notes

`src/core.py` (`stroke_params`, `light_mark_params`, `get_light_mark_flags`),
`src/defaults/config.py`, `src/schemas/config_schema.py`,
`src/generic/fields.py`, `src/generic/runner.py`, `src/generic/assemble.py`,
`src/generic/calibrate.py`, `src/generic/review.py`, `agent/api.py`,
`agent/api_design.py`, `src/tools/make_light_mark_examples.py`,
`web/src/components/LightMarks.tsx`, `web/src/editor/Inspector.tsx`,
`web/src/components/TestDialog.tsx`, `web/src/pages/ResultsPage.tsx`; guide
sections `drawer-light-marks`, `templates-light-marks`,
`process-calibrate-light-marks`. Builds on
[[Knowledge/CRATOR/05_Decisions/ADR-018 - Sample Sheet Calibration|ADR-018]] and the bounded thin-stroke rule in
[[Knowledge/CRATOR/06_Challenges/OMR Detection Challenges|OMR Detection Challenges]].

## Amendment (7 October 2026): new code, same reading

The engine was rewritten as CRATOR's own code
([[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]]) with the
same results on 6,886 sheets, both Light marks levels included. The code named
above now lives in `src/engine/marks.py` (`ink_marks`, `light_marks`,
`read_marks`, `STROKE_DEFAULTS`) and `src/engine/settings.py` (`DEFAULTS`
`stroke_params` / `light_marks`, `LIGHT_MARK_LEVELS`, the `LIMITS` range
checks that replace `src/schemas/config_schema.py`).

## Amendment (4 November 2026): darkness read inside the printed circle

[[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046]]: on drawer templates the
darkness look of Flag if strong (and Decide's standard reading) reads the disc inside the printed circle, so faint
marks that only this setting's look found before are often read by the darkness itself (MBDL001 with Sensitive:
Light mark flags 389 → 102). The Light marks look itself is unchanged and still runs only on questions read blank.
"Standard reads exactly as before" no longer holds for drawer templates.

## Amendment (12 October 2026): ink only inside the printed ring

[[Knowledge/CRATOR/05_Decisions/ADR-027 - Ink Inside the Printed Ring|ADR-027]]: the centre-ink and Light marks
looks now count the reading square intersected with the clear paper inside the printed ring, found per block and
page. With the drawer's boxes (about 1.44x the circle) the square reached the ring, so outlines were read as marks
at Sensitive and Very sensitive, and at Standard with a template a few pixels off. "Standard reads exactly as
before" now holds where no clear ring is found or the square stays inside it (the designer's exact boxes); on drawn
templates whose boxes reach past the ring Standard can differ (owner's 1,289 real sheets: 2 answers, both real marks
inside the bubble). The levels' constants and the example table are unchanged.
