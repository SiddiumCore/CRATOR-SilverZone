---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-05
tags: [crator, decision/adr, icr, review]
---

# ADR-022 — Boxed ICR review rule and expected values

- Status: accepted
- Date: 2026-10-05
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261005-03)

## Context

The owner reported that ICR boxes on dates and mobile numbers went to review very
often although the writing was clear and the value was read correctly. Every
flag said only "Handwriting unclear".

Measured on the owner's 1,289-sheet EBSR batch (in memory, aggregate counts only;
the template had no ICR zones, so the two combs the drawer finds on the blurred
fixture were added to a scratch copy; the exam date, the most common read date,
served as the truth for dates):

- The digits CNN answers about 0.955 for a clear glyph (trained with label
  smoothing 0.05); the rule flagged a zone when any character was below 0.90.
  13.8% of mobile digits and 22.7% of date digits were below it: 70% of mobiles
  and 76% of dates were flagged.
- The flags are mostly real risk: date digits read at 0.85–0.90 were wrong 6.6% of
  the time, at 0.90–0.94 2.1%.
- A segmentation defect: in the date comb the boxes are 4 px apart, two borders
  merged into one wide line that the thickness test then rejected (its reference
  came from thin pen strokes), and the boxes were cut evenly, putting dashes and
  border pieces into the digits. All 8 date borders were found on only 857 of
  1,284 sheets. A thin "1" written against its border was also dropped as a stroke
  of the neighbouring box.

## Decision

- **Segmentation fixed** (`icr._border_lines`, `_split_double_borders`,
  `_is_spill`): double borders a few px apart are split when paper shows between
  them and both lines span the printed box; the thickness reference comes from
  full-height runs; a piece glued to an erased border counts as the neighbour's
  only where the neighbour's stroke continues in the same rows.
- **The threshold stays 0.90** without an expected value, but every reason names
  the box and the second reading: *Handwriting unclear: box 7 is 7 or 1* (or
  *boxes 3, 9 unsure*); an empty box inside the value is *Incomplete: box 4 empty*.
- **Optional expected value per ICR zone** (`format`, drawer label **Expected
  value**): Any value (absent), Every box filled (`full`: *Incomplete: 9 of 10
  boxes filled*), or a date `date-dmy` / `date-mdy` / `date-ymd` (8 boxes, or 6 with
  a 2-digit year). A date that is not a real calendar date, or has an empty box, is
  flagged with code `icr_date` (Results filter **Invalid dates**): *Not a valid
  date: month 17*, *day 31 in April*, *29 February 2023 is not in a leap year*,
  *year 2075 is in the future* (4-digit years 1900 to next year). The check runs
  even when Flag unclear handwriting is off. A format that cannot apply (7 boxes,
  letters) is ignored and the drawer says so.
- **In a date zone a read 1 is accepted from 0.60**: read 1s were right 99.8% of
  the time at 0.75–0.90 and 98.6% below, and a misread 1 almost always makes an
  impossible date, which the date check flags.

## Alternatives considered

All measured; none lowered the flags without letting proportionally more wrong
values through:

- **Lower threshold** (synthetic mobiles, 1,800 values from MNIST test, EMNIST
  fixture and handwriting fonts, `tools/bench_icr.py` generator; 75.6% read fully
  right):

  | Threshold | Flagged | Correct values flagged | Wrong values not flagged per 1,000 |
  |---|---|---|---|
  | 0.90 (kept) | 71% | 64% | 20 |
  | 0.85 | 57% | 47% | 29 |
  | 0.80 | 49% | 38% | 39 |
  | 0.70 | 36% | 25% | 70 |

- **Margin, two-CNN ensemble, test-time variants, per-class calibration:** same
  trade-off.
- **PP-OCRv6 (the bundled free-text reader) as a second opinion**, clearing a CNN
  flag when it reads the same ten digits: flags 71% → 30% but wrong values not
  flagged 20 → 58 per 1,000 (on the CNN's cleaned glyphs; on the raw comb crop
  PP-OCR reads only 48.5% of mobiles right). The two models fail on the same hard
  digits.
- **Retraining the digits CNN** without label smoothing, with synthetic flagged 1s
  and barred 7s: the same 820 of 1,245 real dates right and the same trade-off; not
  shipped.
- **Constrained decoding** (the best valid date): the right digit was the second
  choice in only about half of the misread characters; those values would still
  need review.

## Consequences and risks

- Mobile and other free number flags stay at about 70% until a better model
  exists. That needs real labelled handwriting (for example reviewers'
  corrections, with the owner's consent), not more synthetic data. Shown the
  measured trade-off, the owner chose to keep the strict rule rather than add a
  looser per-zone setting (5 October 2026).
- Authors should set **Expected value** on date combs: on EBSR002 date flags went
  945 → 772 (correct dates still flagged 63% → 45%) with wrong dates not flagged
  18 → 17; exact dates 761 → 820; all date borders found 857 → 1,223 of 1,284.
- Without a format, synthetic dates are flagged less but miss more (correctly cut
  boxes leave confident 1→7 font misreads unflagged); on the real batch misses
  went 18 → 16.

## Invariants

- No relaxed threshold without measured evidence that silent errors do not rise.
- A format is a check, never a correction: values are not changed to fit it.

## Validation

`tests/test_icr_decision.py` (new), all 73 ICR tests; `tools/bench_icr.py`
(reproducible synthetic benchmark: old rule, new rule, new rule with format).

## Related code and notes

`src/generic/icr.py`, `src/generic/assemble.py`, `src/generic/fields.py`,
`web/src/editor/Inspector.tsx`, `web/src/pages/ResultsPage.tsx`,
[[ADR-013 - Zone Codes and ICR]].

## Amendment (6 October 2026, owner review round 5): better reading, a class reader, "Same on every sheet"

**Context.** With the ICR_TEST template (Mobile 10 boxes, Class 1 box, Date 8
boxes) every one of the owner's 1,289 sheets went to review (0 OK). The owner
asked for small offline models or another solution. Research (PP-OCRv6 tiers,
TrOCR, small VLMs such as Florence-2/SmolVLM) found no small model that reads
handwritten boxes better than a per-character CNN with good segmentation: the
forms industry uses exactly that plus validation rules. PP-OCRv6_small (bundled)
read 87 % of the mobiles from cleaned glyphs but 46 % from the raw comb, and as
a second opinion it let wrong values through. So the work went into the causes,
measured on 150 hand-labelled real sheets (mobile, class, date; the labels and
crops stay outside the repository; no real sheet is used for training):

1. **Segmentation** (`icr.py`): faint strokes connected to ink are ink
   (hysteresis against the local background, a grey black-hat, so the shading
   of a box or a tinted comb is never taken for ink; `_with_faint_strokes`); ink over the printed borders is kept
   when it is darker than the border's own tone at that offset
   (`_ink_on_borders`): the base of a 2 on the bottom border and the side of a
   0 against the left one were erased with the border ("2" read as "7", "0" as
   "C"). Mobiles read exactly: 86.5 % -> 93.7 %; dates 74.8 % -> 81-83 %.
2. **Two digit models** (`DIGIT_ENSEMBLE`, new `icr_digits_b.onnx` trained on
   EMNIST/MNIST plus OFL handwriting fonts and procedural Indian-style digits):
   averaged probabilities; a box the two read differently is unsure. Expected
   value "Every box filled" accepts a digit from 0.85 (the synthetic benchmark
   shows lower thresholds let 1.5-4x more wrong values through; the owner chose
   strict); other zones keep 0.90; dates keep 0.90 and 0.60 for a 1.
3. **Class reader** (`icr_class.onnx`, Expected value "Class (1 to 12)"):
   only 54 % of real class boxes held a plain digit (Roman numerals 23 %,
   ordinals 14 %, zero-padded, sections). A whole-box CNN trained on synthetic
   tokens reads 97.1 % of 140 real boxes (29/31 Roman, 18/20 ordinals); 7 %
   flagged at 0.70; no wrong class accepted. The one-box digit reading: 64 %.
4. **Same on every sheet** (ICR zone option `same`, `runstore.apply_same_values`,
   applied in `load_run` like duplicate IDs): a value equal to the batch's
   common value (more than half of the sheets with a complete value, and at least
   3) loses "Handwriting unclear"; a different complete value gets
   `icr_differs` ("Differs from other sheets: 13112023; most sheets have
   13112025"). Edited, verified and error sheets are left alone. On the
   labelled dates: 19 % flagged (75 % before), no wrong date let through; the
   ~1.4 % of confidently misread dates (a 5's bar on the border read "3", a
   based 1 read "2") that no per-character rule can catch are caught.

**Result on the owner's 1,289 sheets** (Mobile "Every box filled", Class
"Class (1 to 12)", Date "Date: day, month, year" + "Same on every sheet"):
581 sheets OK (45.2 %) instead of 0; Mobile flagged on 37.7 % of sheets (71 %
before), Class 10.3 %, Date 25.6 %. Without the new options (template as
saved) the better reading alone gives 161 OK.

**Validation.** `tests/test_icr_class.py`, `tests/test_same_value.py`, updated
`tests/test_icr_decision.py`; `tools/bench_icr.py` now scores the ensemble with
its disagreement; models documented in `src/generic/models/MODELS.md`
(training: `src/tools/train_icr_ensemble.py`); packaged self-test loads all 5 ICR
models.
