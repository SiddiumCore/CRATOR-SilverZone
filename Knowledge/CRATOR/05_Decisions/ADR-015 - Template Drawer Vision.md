---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-10-04
tags: [crator, decision/adr, drawer, vision]
---

# ADR-015 — Template drawer vision

- Status: accepted
- Date: 2026-10-03
- Platforms: shared

## Context

Users must turn an existing sheet (PDF, JPG, PNG, TIFF, phone photo) into a
template by drawing rough boxes, not by typing coordinates. Every proposal must
be exact enough for the engine and must keep working on other scans of the
same sheet.

## Decision

- **Documents** (`src/drawer/documents.py`): images and PDFs (pypdfium2) up to
  20 pages, 80 MB / 80 MP; large PDFs render at a lower dpi instead of failing.
- **Alignment** (`align.py`, `markers.py`): modes `markers`, `page+markers`
  (photo of a sheet on a table), `page`, `none`. Markers are found as concentric
  targets, solid circles or squares inside the windows the runtime
  CropOnMarkers searches, chosen by shape, corner proximity, enclosed area and
  similarity; the real engine is then run to confirm it finds the same four
  marks. The frame keeps the marker rectangle's true aspect (1240 px wide).
- **Runtime marker image**: the drawer hands the engine a **clean synthetic
  marker** of the detected style (designer concentric target / disc / square),
  not a crop of the uploaded scan. A crop carries one scan's blur and scale:
  a template drawn from Silverzone Input_1 with a crop misread 45/50 answers on
  Input_2; with a clean marker both scans read exactly. The crop is kept only
  when the engine cannot verify the clean marker, or the user picked a marker.
- **Bubble grids** (`bubbles.py`, `_grid.py`, `_detect.py`): rings must have a
  constant stroke (rejects digits, letters, the pink "Q" boxes); grids are
  built from rings first, filled marks accepted only with ring shape; no empty
  rows/columns inside a grid. The proposed `bubble` is the engine reading box
  (printed bubble grown into blank paper by up to 22%, never reaching a
  neighbour or a printed label); the printed size is returned too.
- **Auto-detect** finds every regular bubble grid plus barcode/QR zones
  (zxing-cpp safe formats), numbers questions left to right, and in the UI
  skips anything already covered by the user's fields.
- **Printed marking example** (round 3): a one-row or one-column group of at
  least three circles that are all partly inked (fill between 0.1 and 0.8) is
  the "how to mark" legend (✓ ⊗ ⊙ ◐ beside a filled circle), not a question:
  `autodetect_page` drops it (`marking_example` in `src/drawer/bubbles.py`). A
  real row always has clearly empty or clearly filled bubbles. Proposed as a
  question it took a number and shifted every block after it (designer quick
  test: a "Question 18" between Q1–17 and Q18–34).
- **Zone snapping** decodes barcodes from the full-resolution original scan via
  the stored page→original transform; ICR snapping finds the box comb.
- The alignment record (`align.json`) is authoritative on save: preprocessors,
  page size and processing size come from it, never from the browser.
- **Faint dropout-ink rings** (owner's EBSR sheets, pink rings only 4–15 levels
  below the paper): the reference is loaded in colour, and a matched filter
  built from the page's own confirmed rings recovers the faint rings. Further
  rules handle printed letters, label columns and question-number bridges.
  Result: every field correct on 28/34 EBSR sheets; the other 6 are absent
  sheets whose filled "Absent" bubble is not proposed (accepting lone filled
  marks would make the designer's printed marking example a field).
- **Outside the marker frame:** align writes `reference_full.jpg` (the scan
  around the frame, up to `ZONE_MARGIN` = 0.5 of the page) with its page-px
  `referenceRect`; saved templates keep it as `crator.referenceFull`. The
  editor shows it with the frame dashed; zones (not bubble fields) may be
  drawn there, and ICR combs there are auto-detected and snapped (border
  colour separates printed boxes from pen strokes).
- **Editor workspace** (`web/src/editor/*`, `web/src/ui/workspace.tsx`), shared
  with the designer:
  - a collapsible tool rail with names, keys and descriptions;
  - an options bar and a status bar;
  - properties above layers (lock and eye);
  - marquee and multi-select, smart guides, lock in place (`locked: true`,
    click-through), hide (editor only);
  - align/distribute/match size, copy/paste/duplicate, live inputs with one
    undo step per field;
  - "Use defaults" and a "Paper type / set" quick setup.
  - Round 3: a block with several answers gets one column per answer
    (`Choice_1`, `Choice_2`, like `src/drawer/bubbles.py`); renaming a block
    renames columns derived from its name; Shift/Ctrl+click toggles while
    Shift/Ctrl+drag moves (straight / without guides); new handwriting zones use
    the offline reader when installed (`GET /api/drawer/capabilities`);
    auto-detect continues the question numbering; built-in templates show every
    panel read-only.
  - Keys:

    | Group | Keys |
    |---|---|
    | Tools | V select, H hand, M R N D C X U F B Q K W G |
    | Arrange | Alt+A/D/H/W/S/V align, Alt+Shift+H/V distribute |
    | Lock | Ctrl+/ |
    | View | Ctrl+=/−/0, Shift+0 (100%); wheel scrolls, Ctrl+wheel zooms |
    | Help | ? opens the shortcut sheet |

## Accuracy

- 810/810 sloppy rectangles (5 blocks × 2 scans × 81 margins) give exactly
  10×4 MCQ; 400 random rectangles, 0 failures; gaps within ±0.9 px.
- A template built purely from auto-detect reads the same 50 answers and 5
  choice fields as the production template on both scans
  (`tests/test_drawer_api.py`, both directions).
- Public sample sheets: exact rows/cols on 15 of 16 sample families; median
  centre error 0.15–0.9 px on most. Known gaps: bracket-style "[A]" bubbles,
  sample1 (markers outside the engine's search bands).

## Performance

`autodetect_page` 230–270 ms on 1240×1760; `propose_field` median 28 ms;
`align_document` 0.1–0.5 s.

## Validation

`tests/test_drawer_*.py`: 127 collected; in the round-3 full run 125 passed and
2 are documented xfails (`test_drawer_samples.py`: bracket "[A]" bubbles of the
WAEC sample, and sample1 whose markers sit outside the engine's search band).
Includes `tests/test_drawer_api.py`, `tests/test_drawer_ebsr.py` (faint
dropout-ink rings on blurred EBSR fixtures) and `tests/test_drawer_round3.py`
(unique duplicate names, `GET /capabilities`, numbering from the start label,
`test_autodetect_skips_the_printed_marking_example`); paper type / set quick
setup: `tests/test_paper_type.py`.

## Related code and notes

`src/drawer/*`, `agent/api_drawer.py`, `web/src/editor/*`.
