---
type: challenge
status: resolved
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, challenge/ui, challenge/outputs, challenge/drawer]
---

# Generic UI and output challenges

Problems solved in owner review rounds 2 (`624f3e3`) and 3 (`c6863d7`), both on
4 October 2026. Design notes: [[Knowledge/CRATOR/03_Architecture/Generic Platform|Generic Platform]],
[[Knowledge/CRATOR/05_Decisions/ADR-015 - Template Drawer Vision|ADR-015]],
[[Knowledge/CRATOR/05_Decisions/ADR-016 - Post Run Evaluation|ADR-016]],
[[Knowledge/CRATOR/05_Decisions/ADR-017 - Sheet Designer and Printing|ADR-017]].

## Non-Latin names broke downloads (round 3)

- **Symptom:** downloading the answer-key template of a batch whose folder name
  is in Hindi, or the designer preview PDF of a sheet with a Hindi name, failed
  instead of saving the file.
- **Root cause:** HTTP header values must be Latin-1 (Starlette encodes them
  so), and the file name was put into `Content-Disposition` as it was.
- **Fix:** `api_eval._attachment` and `api_design._inline_disposition` send an
  ASCII `filename` (non-ASCII characters dropped, spaces collapsed, a fixed
  fallback such as `answer key.xlsx` or `sheet.pdf` when nothing is left) plus
  the real name as RFC 6266 `filename*=UTF-8''<percent-encoded>`, which
  browsers prefer.
- **Evidence:** `tests/test_design_pdf_name.py`,
  `tests/test_followups_round3.py::test_answer_key_template_download_with_a_hindi_folder_name`
  and `::test_download_name_keeps_the_latin_part_of_a_mixed_name`.
- **Do not regress:** every download whose name comes from user data uses one
  of these helpers; never put a raw name into a header.

## The printed "how to mark" example shifted question numbers (round 3)

- **Symptom:** auto-detect on the designer's quick-test sheet proposed the
  printed marking legend (✓ ⊗ ⊙ ◐ beside a filled circle) as a one-row
  question; it took a number, so a "Question 18" appeared between Q1–17 and
  Q18–34 and every later block was numbered one too high.
- **Root cause:** the legend looks like one row of rings, and the grid finder
  accepts rings with marks in them.
- **Fix:** `autodetect_page` drops a one-row or one-column group of three or
  more circles that are all partly inked (fill 0.1–0.8): a real row always has
  clearly empty or clearly filled bubbles (`marking_example` in
  `src/drawer/bubbles.py`).
- **Evidence:** `tests/test_drawer_round3.py::test_autodetect_skips_the_printed_marking_example`
  (Q1–17, Q18–34, Q35–50 on the rendered preset).
- **Do not regress:** keep the 28/34 EBSR result and the auto-detect accuracy
  tests in `tests/test_drawer_*.py` green when touching this rule.

## A stopped grading left `.tmp-<pid>` files beside the results (round 3)

- **Symptom:** cancelling a grading while it wrote its files (or the grading
  process dying) left files such as `<folder>_Results.tmp-1234.xlsx` next to
  the results.
- **Root cause:** each grading file is written under a temporary name and moved
  into place when complete; terminating the grading child process skips its own
  clean-up.
- **Fix:** when the child ends without a result, the agent calls
  `scoring.pipeline.remove_temp_files(folder, files_dir, pid)`, which deletes
  only the exact names `temp_file_paths` lists for that process (results
  workbook, CSV, analysis PDF, report cards, `evaluation_result.json`),
  retrying a locked file for up to 5 s. Later gradings also remove matching
  temporary files older than an hour (`_remove_stale_temp_files`).
- **Evidence:** `tests/test_followups_round3.py::test_temp_files_of_a_stopped_grading_are_removed_and_nothing_else`,
  `::test_grading_removes_temp_files_left_by_a_killed_grading_long_ago`,
  `::test_cancelled_grading_leaves_no_temp_file_beside_the_results`.
- **Do not regress:** never delete by a loose pattern near the user's result
  files; only the computed names (or the anchored stale patterns).

## Editor zoom buttons ignored clicks and tooltips were clipped (round 2)

- **Symptom:** in the template drawer the zoom in/out buttons did nothing when
  clicked, and tooltips in the scrolling tool rail were cut off.
- **Root cause:** the canvas called `setPointerCapture` on every pointer press
  on its container, which held the zoom buttons, so their clicks were
  redirected to the canvas. Tooltips were rendered inside containers with
  `overflow` hidden or scrolling.
- **Fix:** the zoom controls moved out of the capturing canvas into the editor
  status bar (`ws-zoom`); `ZoomableImage` ignores presses that start on its own
  controls and captures the pointer only once a drag from the image has really
  moved. One app-wide `TooltipLayer` renders a single delayed tooltip in a
  portal with fixed coordinates, driven by `data-tip`, `data-tip-key`,
  `data-tip-desc` and `data-tip-side`; menus are also portalled.
- **Evidence:** round-2 browser verification; no automated test (UI pointer
  behaviour).
- **Do not regress:** never put clickable controls inside an element that
  captures the pointer on press; use `data-tip` rather than local tooltip
  markup inside scrolling panels.

## Related code

`agent/api_eval.py`, `agent/api_design.py`, `src/scoring/pipeline.py`,
`src/drawer/bubbles.py`, `web/src/editor/EditorCanvas.tsx`,
`web/src/editor/DrawerEditor.tsx`, `web/src/components/ZoomableImage.tsx`,
`web/src/ui/TooltipLayer.tsx`.
