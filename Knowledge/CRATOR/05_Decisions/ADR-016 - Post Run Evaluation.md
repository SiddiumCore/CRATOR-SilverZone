---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-06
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
  its parent exists; never inside `.crator`; `pipeline.resolve_files_dir`); the
  xlsx/csv/pdf go there, the record stays in `.crator`, and
  `evaluation_summary.json` remembers the folder. `POST /api/eval/open` opens
  only the paths recorded there (Explorer/Finder through the platform adapter).
  `POST /api/eval/key-template` builds the Excel key from the on-screen config.
- **Key import merges per field** (round 3): `keys.import_key` returns
  `stated`, per question the override fields its row gives a value for
  (`marks`, `bonus`, `drop`; an explicit "no" counts). The Key tab
  (`mergeImportedOverrides` in `web/src/evaluate/KeyTab.tsx`) replaces only
  those fields and keeps the rest of the question's settings (weight, own
  marks, a bonus or drop the file does not mention).
- **Downloads with any name**: the answer-key template is sent with
  `Content-Disposition` holding an ASCII `filename` (non-ASCII dropped, fallback
  `answer key.xlsx`) plus the real name as RFC 6266 `filename*=UTF-8''…`
  (`api_eval._attachment`): header values must be Latin-1, so a Hindi folder
  name used to fail the download.
- **Stopped grading leaves no temporary files**: each grading file is built as
  `<name>.tmp-<pid>` and moved into place; when the grading process is cancelled
  or dies, `pipeline.remove_temp_files` deletes exactly the names
  `temp_file_paths` lists for that pid (retrying a locked file for up to 5 s);
  stale ones older than an hour are also cleared by later gradings.
- **Precision and determinism** (calculation audit, 2026-10-06): section marks
  and totals are rounded once to 6 decimals; the total adds the *unrounded*
  section marks (adding rounded thirds gave 11.999999 for 12, splitting ties and
  failing a student exactly on the pass mark), percents and SEM use unrounded
  values, the pass mark is compared at the same 6 decimals (a student lifted to
  it by grace passes), and without a pass percent only section minimums decide.
  The histogram counts with its published edges; numeric common values list
  equal shares by value (set order changed between processes). Excel ranks use
  the General format (fractional 2.5 showed as 3) and the marks format shows
  decimals when any section mark or question maximum has them; report-card
  tiles shrink a long score instead of cutting it; the cover's highest/lowest
  percent is the students' own (sets can have different maxima).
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
- Non-Latin names render as boxes in the analysis PDF and report cards on both
  platforms: `report_pdf` uses reportlab's Helvetica unless a `fontPath` option
  is passed, and the grading pipeline never passes one (known limitation;
  follow-up: bundle or locate a Unicode font). The designer's own PDFs are
  different: `src/design/fonts.py` falls back to installed TrueType fonts.

## Validation

`tests/test_scoring_*.py` (237 collected, all passed in the round-3 full run:
every answer syntax, partial scheme incl. the JEE table, ranks, statistics
against hand-computed values), `tests/test_eval_design_api.py::test_evaluation_flow`,
`tests/test_eval_round3.py` (one scoring choice per question, output folder
rules, open only recorded files, key template from the screen),
`tests/test_followups_round3.py` (non-Latin download names, `stated` in key
import, temporary files of a stopped grading removed and nothing else).
`tests/test_scoring_oracle.py` (calculation audit): an independent oracle
(exact fractions, written from the documented rules, never imports the engine)
scores ~750 seeded random and boundary cases and every student, section, item,
reliability and summary figure must match; `tests/test_scoring_regressions.py`
holds one test per audit fix, each failing on the code before it.

## Related code and notes

`src/scoring/*`, `agent/api_eval.py`, `web/src/pages/EvaluatePage.tsx`,
`web/src/evaluate/*`, [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]].
