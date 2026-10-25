---
type: challenge
status: committed-not-released
platforms: [shared]
last_verified: 2026-10-25
tags: [crator, challenge/accuracy, challenge/speed, marker-alignment, validation]
---

# Reading validation of 25 October 2026: E2, E8, P1 and P4

The owner chose a validation session for the reading findings of the 24 October inspection (answer 3a, 24 October
2026; P4 added with "1 A 2 A 3 A" on 25 October 2026). Rule for this kind of change (Owner Rules): speed may drop at
most 2%, validate on many sheet designs, never fit to his batch, better everywhere or revert.

**Outcome:** P1 (a faster marker search) and P4 (cheaper folder watching) are built and validated: identical results
on every sheet, much faster. E8's rule is wrong for CRATOR's markers and is not used. E2 (sheets that fill less of the
scan) was built three ways and **not kept**: each version turned at least one correctly refused sheet into a sheet
read with a wrong frame. Owner, 25 October 2026, answering the report with "1. A 2. A": commit and push P1 and P4;
leave E2 for now and revisit it if a customer has this problem. P1 and P4 are committed and pushed as `8d6f476`; nothing
is built or released.

Findings note: [[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]. Decision for P1:
[[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]].

## Corpus and method

- **Real sheets, 8,115 pages:** the owner's EBSR002 (1,289), EBSR125 (447), RBSR018 (543), EBJR002 (403) and Mix (20)
  batches, each with three marker templates that share the bullseye mark at three scales (`ebsr0021273`,
  `ebsr0021278`, `olympiad-50`; the size chosen today is 52%, 46% and 40%, the last one the floor of the size range),
  plus every bundled marker sample (`samples/sample1`, `sample5`, `community/UmarFarootAPS`, `inputs/` with
  `olympiad-50` and `templates/main`). Real scans read-only; counts only here.
- **Bordered copies, 972 sheet reads:** 20 sheets of each batch (not Mix) and the two bundled inputs, with a white
  border of 0, 10, 15, 20, 30 and 40% of each side, so the true marker frame is known (the unbordered one, shifted).
  Private folder outside the repository, deleted after the session.
- **Decision study:** one pass per page records every marker size's best match in each corner (today's 11 sizes plus
  34, 28, 22 and 16%), with the template's own `MarkerCrop` object and the runner's exact settings. Every candidate
  rule is then replayed on that matrix. Self-check: the replayed "today" rule equals `MarkerCrop.best_size` on all
  8,115 pages (0 mismatches).
- **End to end:** the app's own command (`main.py --generic`, 8 workers) with the committed code and with the new code
  swapped in place, compared sheet by sheet (status, answers, issues).
- Scripts and raw results: `D:\AI_Models\Atlas_HQ\state\review\crator\validation_2026-10-25\`.

## P1: the marker search is most of the time per sheet

Single thread, 200 EBSR002 sheets: the size search took a median 82 to 88 ms of a 107 to 109 ms sheet; the same work
for three sizes took 13 to 21 ms.

| Rule (replayed on 8,115 pages) | Sizes measured per page | Decisions different from today |
|---|---|---|
| Today: all 11 sizes | 11 | 0 |
| Coarse to fine (all 11 at half resolution, the best 3 again at full) | 3 at full resolution | 60 |
| The previous sheet's size and its neighbours first (the inspection's option a) | 3.64 | 11, and depends on thread order |
| A fixed size per batch and its neighbours, kept only when it beats them and all corners clear the threshold by 0.10 | 2.83 | **0** |

Without the 0.10 margin the fixed size gave 4 different decisions; all 4 were sheets without real markers (scores 0.3
to 0.6 at every size, positions scattered) that the frame check refuses anyway. Chosen: the fixed size with the 0.10
margin, learned from the batch's first clear sheet in file order, so a batch always reads the same way
([[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038]]).

End to end with the final code: **0 differences on 9,087 sheet reads** (8,115 real, 972 bordered): every status,
answer and issue identical to the committed code.

## P4: the handwriting reader's folder watch

`StagedMatrices` listed the staging folder every 50 ms while the bubble run lasts; a listing costs about 1 ms per
1,000 files (the inspection's measurement), so with thousands of waiting sheets it kept a fifth of a core busy. Now it
waits at least 20 times as long as the last listing took: a folder of up to about 2,500 files is still listed every
50 ms (no change), and the watch never uses more than about a twentieth of a core. No reading change.

## E8: "the size with the best worst corner" is wrong for these markers

Replayed always: it changes the size on 41 sheets that read today. Used only for sheets refused today, together with
smaller sizes, it picks bubbles: a marker of 22% or 16% (6 to 8 px) matches a filled bubble better than the real mark.
On bordered Olympiad sheets with a 10% border the real marks were found at 34% (a near-perfect rectangle, weakest
corner 0.51), but the rule chose 16% (weakest corner 0.60, four bubbles). Not used.

## E2: sheets that fill less of the scan (not kept)

Measured on the bordered copies, `olympiad-50` (whose marker already matches at the floor): today every copy with a
10% or 15% border is refused. Frames found at the marker step (true frame known):

| Rescue for sheets refused today | 10% border: right / wrong | 15% border: right / wrong |
|---|---|---|
| Down to 16%, best weakest corner (version 1) | 32 / 50 | 5 / 77 |
| 34% and 28% only (version 2) | 78 / 4 | 51 / 31 |

Version 2 sent every rescued frame through ADR-035's page check. End to end on the real sheets it read 3 refused
sheets with the flag *Alignment unsure*: `sample5` (frame right), `sample1` (one mark on handwriting: wrong) and one of
the owner's EBSR002 sheets (one mark on a small dot below the real target: wrong). Version 3 also refused
rescued frames that are not square (ADR-035's 5° and 8% limits): `sample1` was refused again, but that EBSR002 sheet's
wrong frame is only about 3° off square and was still read and flagged. Every version therefore turned at least one
correctly refused sheet into a sheet with a wrong frame, and none read an extra sheet of the owner's real batches
correctly. The rescue was removed; the source has no E2 change.

Also measured: above a 15 to 20% border the top markers leave the top fifth of the page that CRATOR searches (see D5),
so no size rule can help there.

**Proposal (parked by the owner on 25 October 2026 until a customer has this problem):** a rescued frame is read only when it is square as tightly as a correct flatbed scan
(ADR-035 measured at most 0.81° and 1.1% for those) and, when the template has a picture, matches it; otherwise it is
refused as today. On this corpus that keeps `sample5` and the bordered Olympiad copies and refuses both wrong frames,
but the limit would come from the earlier ADR-035 measurement, and phone photos (up to 11.5° off square) would never
be rescued.

## Verification

- Tests: `tests/test_inspection_fixes.py` gains 6 test cases (the hint kept, the hint not clear in two ways, the hint
  on every bundled marker design, the batch learning its size, the watcher's wait). Against the committed code all 6
  fail; with the change they pass. Affected suites: 738 passed, 2 known skips.
- Speed, the owner's rule of at most 2% slower: `tools/bench_speed.py`'s command (`main.py --generic`, CSV and Excel),
  the committed code and the new code swapped in place, 3 alternating rounds, each the best of 2, mean of the rounds,
  25 October 2026 06:26 to 06:34 (PC idle except the Wedding site's Vite dev server, about one core of 28):

  | Set | 8 workers | 18 workers | 24 workers |
  |---|---|---|---|
  | Owner's 1,289 EBSR002 scans (`ebsr0021273`), reading | 6,577 to 9,800 (+49.0%) | 9,778 to 14,834 (+51.7%) | 9,972 to 15,139 (+51.8%) |
  | Same, whole command | 6,183 to 8,938 (+44.6%) | 8,939 to 13,013 (+45.6%) | 9,086 to 13,234 (+45.7%) |
  | 400 Olympiad sheets (`olympiad-50`), reading | 5,152 to 7,191 (+39.6%) | 6,901 to 9,640 (+39.7%) | 6,766 to 9,421 (+39.3%) |
  | Same, whole command | 4,455 to 5,890 (+32.2%) | 5,705 to 7,438 (+30.4%) | 5,606 to 7,302 (+30.3%) |

  Answers identical: 0 differing CSV cells (1,290 and 401 rows), 0 differing sheet records, Excel identical except
  Run info "Started" and "Processing speed".
- Full suite on the final code, 25 October 2026 06:35 to 06:48 IST: **11,346 tests, 0 failures, 0 errors, 11 skips**
  (the known ones; 11,334 before, plus the 6 native launcher tests and these 6).
