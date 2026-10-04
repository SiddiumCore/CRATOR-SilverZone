---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, decision/adr, evaluation]
---

# ADR-016 — Post-run evaluation (grading)

- Status: accepted
- Date: 2026-10-03
- Platforms: shared

## Context

Teachers need marks, ranks and analysis from a processed batch: answer keys
(typed, imported from Excel, or taken from a scanned master sheet), several key
sets, negative and partial marking, sections, bonus/dropped questions, grades,
pass rules, ranking with tie-breaks, ranked Excel output and an analysis PDF.

## Decision

- Grading is a **separate step after the run**, never inside the reader, so it
  cannot slow reading and can be repeated after review edits.
- One config per run at `.crator/evaluation.json` (`src/scoring/config.py`;
  canonical shape documented in its module docstring). `normalize_config`
  accepts friendly inputs (`"A/C"` any-of, `"A+C"` all-of, `"2.5 ± 0.01"`,
  `"2.45..2.55"`, `"*"` bonus) and stores canonical values.
- `src/scoring/engine.evaluate` scores every sheet through `load_run` (so edits
  and handwriting are included): per-section marks, partial schemes
  (`proportional`, `proportional_penalty`, `jee_advanced`, `per_option`),
  multi-mark policy, attempt limits, caps/floors, grace (uniform or to-pass),
  grade bands, pass percent + section minimums, five rank methods with ordered
  tie-breaks and optional group ranks, NTA/mid-rank percentiles, z/T scores.
- Item analysis: p (difficulty), D (27% groups, fractional ties), corrected
  point-biserial, option shares, distractor correlations, KR-20/alpha/SEM,
  flags (`possible_miskey`, `negative_discrimination`, `low_discrimination`,
  `too_hard`, `too_easy`, `nonfunctional_distractor`) only with ≥10 students.
- Outputs: `<folder>_Results.xlsx` (ranked, constant-memory for huge runs),
  optional CSV, `<folder>_Analysis.pdf` (matplotlib Agg only — never pyplot,
  see [[Knowledge/CRATOR/05_Decisions/ADR-008 - Lazy Matplotlib Loading|ADR-008]]),
  optional student report cards PDF.
- The agent runs grading as a background job (`/api/eval/run`) and caches the
  parsed result for the dashboard (`/api/eval/result`, paged `/api/eval/students`).
- **One scoring choice per question** (owner review, round 3): use the key /
  any answer is correct (`*` in that set) / bonus for everyone / bonus if
  attempted / drop. The engine applies drop, then bonus, then the key;
  `normalize_config` never keeps two of them (dropped + bonus stays dropped, a
  `*` key on a dropped or bonus question is removed, except a set's only answer,
  which is kept with a warning). Scores of earlier configs are unchanged.
- **Output folder**: `/api/eval/run` takes `outputDir` (absolute; created when
  its parent exists; never inside `.crator`); the xlsx/csv/pdf go there, the
  record stays in `.crator`, and `evaluation_summary.json` remembers the folder.
  `POST /api/eval/open` opens only the paths recorded there.
  `POST /api/eval/key-template` builds the Excel key from the on-screen config.
- The Students list state (`tab`, `student`, `sq`, `sf`, `sp`) lives in the
  evaluate URL (replaced, never pushed), so going back from a student's answer
  in Results reopens that student; Results shows a "Back to <name>" button from
  the `back`/`backLabel` link parameters (only `#/evaluate` targets).

## Performance

| Task | Time |
|---|---|
| evaluate 2,000 × 100 | 0.12 s |
| evaluate 20,000 × 200 | 1.8 s |
| Analysis PDF 2,000 × 100 (49 pages) | ~1.4 s |
| Excel 2,000 × 100 | 1.2 s |
| Report cards 2,000 pages | ~22 s |

## Consequences and risks

- Unknown-set sheets score 0, are flagged and left out of statistics/ranks.
- Non-Latin names render as boxes in the PDF unless a Unicode font is bundled
  (follow-up; see [[mac_updates]] for the font path on Mac).

## Validation

`tests/test_scoring_*.py` (230 tests: every answer syntax, partial scheme incl.
the JEE table, ranks, statistics against hand-computed values),
`tests/test_eval_design_api.py::test_evaluation_flow`.

## Related code and notes

`src/scoring/*`, `agent/api_eval.py`, `web/src/pages/EvaluatePage.tsx`,
`web/src/evaluate/*`, [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
