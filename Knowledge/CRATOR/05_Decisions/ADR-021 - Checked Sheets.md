---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-05
tags: [crator, decision/adr, evaluation, output]
---

# ADR-021 — Checked sheets

- Status: accepted
- Date: 2026-10-05
- Platforms: shared (Mac checks in [[mac_updates]] CHG-20261005-02)

## Context

The owner asked for each student's scanned sheet to be returned with the marking
drawn on it: the student's marks, which answers were right or wrong and the right
answer, as an older program did (reference video `To_get_idea.mp4`, 4:08–4:42:
green text totals, ticks and crosses, blue boxes). It had to be modern, exact
and fast on all cores, and "include everything".

## Decision

- **Engine** `src/scoring/checked_sheets.py`; Evaluate option **Checked sheets
  (images)** (default off) writes `<batch> Checked sheets\<Roll - Name>.jpg`; the
  student dialog's **Checked sheet** view draws any student on demand
  (`GET /api/eval/checked-sheet?dir&index[&download=1]`); `/api/eval/open`
  accepts `which: "checked"`.
- **Drawn on the aligned page**, re-rendered from the original scan through the
  run's page→scan transform (the transform the bubbles were read with), so the
  template's bubble rectangles apply exactly. Marks come from
  `evaluation_result.json` with the run record (including reviewer corrections),
  never from reading the scan again.
- **A header band above the sheet** (nothing on the sheet is covered): exam,
  student, total and percentage, rank, grade, pass or fail, a card per section,
  the answer counts and a legend.
- **Colours:** green box = marked and right; red = marked and wrong (every mark of
  a multi-marked question); blue = the right answer the student missed (outside a
  red box when that option was also marked); dashed amber = the right answer of an
  unattempted question (a solid box is always the student's own mark); amber =
  partial credit; grey = bonus, dropped or ignored. White halo under every mark
  (reads on white, bone, pink and green paper).
- **Badges** (tick, cross, dash, star, slash; vector strokes) and the marks label
  (`+4`, `−1`, `+0.75`) go beside each question on empty paper, found with a print
  map made once per batch from the first three aligned scans
  (`InkMap`, local-contrast ink on the darkest channel). Placement rules:
  - right of a row of options (else left), below a column (else above), below a
    grid read as one value (else right, above, left); never over a bubble, print,
    write-in boxes, zones or another badge;
  - **never nearer the next print than its own bubbles** on the "after" side
    (right of a row, below a column): that print is usually the next question's
    number and a badge against it reads as that question's (on the EBSR sheets the
    tick of question 1 sat against the printed "11");
  - one size per field, the largest that fits nearly all of its questions
    (labels dropped at the smaller sizes); a question with no free place may graze
    up to about a quarter print (the ring of its own printed bubble), never a
    question number;
  - a field without room for more than 15% of its badges shows none, and identical
    fields side by side (the columns of one block) share that decision: the boxes
    alone then carry the verdicts;
  - the label room covers every label a question can get: right, wrong, blank, a
    numeric multiple-mark penalty and, in a partial-marking section, two-decimal
    partial credit.
- **Text:** Pillow with the UI's Geist (WOFF2, needs FreeType with brotli),
  falling back to reportlab's Vera; system fonts for names outside Latin-1
  (Nirmala UI on Windows).
- **Speed:** a spawn process pool inside the daemonic grading child (the child
  turns its own daemon flag off; workers watch it and exit with it), as many
  workers as `cpu_budget` allows; the geometry goes to the workers through a
  temporary file (larger start-up arguments made Windows start them one after
  another). Fewer than 24 sheets: threads in the child. Greyscale scans are
  decoded and warped as one channel.
- **Atomic output:** a batch is written into `<stem> Checked sheets.tmp-<pid>` and
  swapped in when complete; a stopped grading leaves at most that folder, which
  `pipeline.remove_temp_files` deletes.

## Alternatives considered

- **Draw on the original scan with transformed rectangles:** skewed boxes on
  skewed paper; the aligned page is straight and exact.
- **Write the summary on the sheet:** covers print on unknown layouts.
- **Fixed badge offsets:** collide with question numbers on many sheets; the print
  map makes placement layout-independent.
- **Always show badges, smallest size, wherever least covered:** on tightly packed
  sheets this put each tick against the next question's number or over the row's
  own number, so a correct reading looked wrong.

## Consequences and risks

- About 0.4–1 MB per student (JPEG quality 88, 1,600–1,800 px wide).
- A corrected answer is boxed at the corrected option even if the ink is
  elsewhere (what is drawn is what was scored).
- Without raqm, complex-script names render unshaped in the fallback font.
- On hybrid CPUs the rate levels off around 12–16 workers.
- The frozen spawn pool from a child process must be checked in every packaged
  build (grade at least 24 sheets with the option on).

## Invariants

- The scan is never re-read for marks; drawing follows the evaluation result.
- No mark covers a bubble; a badge never reads as another question's.
- Output appears only complete (staging folder, then swap).

## Validation

- `tests/test_checked_sheets.py` (13): box pixels centred on the student's ink in
  the verdict colours, header and names, staging and stop, temp clean-up, long
  paths and unreadable scans, worker processes equal to threads, the daemonic
  grading child starting its pool, the API, badge placement on a tight two-column
  sheet (no badges) and a roomy one (all badges, clear of the next number), hidden
  badges not drawn, label room for partial credit.
- Placement A/B (5 October 2026, with and without the proximity rule): guide demo
  exam (100 questions) and four legacy samples unchanged; JEE pattern: only the
  four matrix-match rows of Q72 change (their "+0.75" label overran the printed
  "16"; now unlabelled like Q71's); EBSR fixture (five tight columns): all 50
  badges hidden, boxes only.
- Packaged self-test `check_checked_sheets`: the bundled Geist must load, a header
  and a badge render.
- Speed (i7-14700K, quiet machine, 5 October 2026, 400 synthetic students through
  the spawned grading process, 27 drawing workers): about 6,900 images/min from
  300-dpi scans and 9,600/min from 150-dpi scans on the built-in Quick test
  (50 questions), reproduce with `python tools/bench_checked.py --students 400
  --dpi 300`; denser sheets draw slower (the built-in Standard exam, 100 questions:
  about 5,900 and 8,300).

## Related code and notes

`src/scoring/checked_sheets.py`, `src/scoring/pipeline.py`, `agent/eval_worker.py`,
`agent/api_eval.py`, `web/src/evaluate/ResultsTab.tsx`, guide chapter
`04-evaluate.md` (Checked sheets), [[ADR-016 - Post Run Evaluation]].

## Amendment (6 October 2026, owner review round 5)

The owner found the blue boxes confusing, the header too tall, and asked to
choose what identifies the student.

- **Colours by option, not by the question's verdict.** Green: every option of
  the correct answer, marked (filled bubble) or not (empty bubble: the answer
  missed). Red: a marked option that is not in the answer, each mark judged on
  its own. Grey: marks on bonus, dropped or ignored questions (no answer shown).
  A right answer boxes only the student's marks (with alternative keys the other
  alternative is not boxed). Numeric digits green right, red wrong, grey not
  scored; the key text is green. Blue, dashed amber, amber and the double outer
  box are gone. Badges unchanged.
- **Header:** a three-line strip of about 128 px at 1,600 wide (155 px with a
  second line of sections, then "+N more") instead of the 400 px band: exam, set
  and a legend of only what the sheet shows; the student's details in the chosen
  order (first in large type, next two small), total, %, grade, pass/fail;
  section marks and the counts. No rank, no file name (only if a student has no
  details at all). Texts are fitted, never overlapping. Nothing is drawn on the
  scan except boxes, badges and marks labels (a test proves it).
- **Identity:** `studentColumns` is ordered (Grades & ranking → Student details:
  add, reorder, remove) and drives checked sheets, report cards, the PDF and
  Excel tables and the student dialog. Default order: names, then ID. Saved
  settings keep their order. With none chosen, checked sheets use the template's
  name and ID fields (a barcode/QR/ICR value only without either).
- **Validation:** `tests/test_checked_sheets.py` (18 tests). Speed unchanged:
  best 6,723 -> 7,070 images/min (400 students, 300 dpi, `tools/bench_checked.py`).

## Amendment (6 October 2026, owner review round 6): header preview

The owner asked how to put the name (printed below a barcode on the sheet)
first: the order must not depend on the sheet's layout and must be obvious.

- The Student details order (Grades & ranking, now a full-width panel) is
  edited against a **live preview of the real header strip**: rows drag by a
  grip (Esc cancels), ↑/↓ buttons and Alt+↑/↓ for the keyboard, moves announced.
  `header_preview()` draws the strip with `_cached_renderer`, the same cache and
  painter as `render_student`, so it is pixel-identical to the sheet's header
  (test). Endpoint `GET /api/eval/checked-header-preview?dir&columns=<JSON>[&width]`
  (same folder/registry checks as the other eval routes; ETag over columns,
  width, result, settings, template and run files).
- Drawn for the first graded sheet with the last grading's marks; before any
  grading, the first aligned sheet's real details with example marks, labelled
  "Example score: grade once to see real totals" in the strip. A grading none
  of whose students is still in the run gives 404, not an example.
- Results tab, with Checked sheets ticked: "Top of each sheet: Name · Roll ·
  Class — Change" opens the panel.
- Rejected: deriving the order from the template's layer order (it would tie
  editing z-order to reports and give one fixed order per template).

## Amendment (6 October 2026, owner review round 7): no app name, no date

- The owner asked to remove "Checked with CRATOR" and the date and time from
  the header. Line 1 is now the exam (and set), a set note and the legend.
  `paint(info, stamp)` keeps its parameter for callers and saved specs but no
  longer draws it.
- `DRAWING_VERSION` (`src/scoring/checked_sheets.py`) is part of the ETags of
  `GET /api/eval/checked-sheet` and `GET /api/eval/checked-header-preview`:
  raise it whenever the look changes, or a browser keeps showing images drawn
  the old way (it revalidates and would get 304 for an unchanged run).
